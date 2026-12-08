from django.contrib import messages
from django.contrib.auth import get_user_model
from django.contrib.auth.decorators import login_required
from django.db.models import Case, IntegerField, Min, Q, Value, When
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils.translation import gettext as _
from django.views.decorators.http import require_POST

from .. import rules, services
from ..choices import FeedbackType
from ..forms import CommentForm, FeedbackForm, FeedbackStaffForm, TriageForm
from ..models import Feedback, Page, Tab
from ..references import names_matching_english
from ..statuses import FEEDBACK_STATUS_BY_CODE, FEEDBACK_STATUSES, NEW
from ..timeline import build_timeline
from .common import can_add_attachments, distinct_page_and_tab_values, staff_required

# Sortable list columns: URL key -> ORM field.
SORT_FIELDS = {
    "id": "pk",
    "type": "type",
    "page": "page",
    "tab": "tab",
    "article": "article_id",
    "description": "description",
    "author": "author__username",
    "status": "status_rank",
    "date": "created_at",
    "vendor": "vendor_ref",
}


@login_required
def feedback_list(request):
    # Remember the list (filters + sort) for the "back" button of the detail page.
    request.session["feedback_list_url"] = request.get_full_path()

    # Sort statuses by workflow order (statuses.py), not by alphabetical code.
    status_rank = Case(
        *[When(status=s.code, then=Value(i)) for i, s in enumerate(FEEDBACK_STATUSES)],
        default=Value(len(FEEDBACK_STATUSES)),
        output_field=IntegerField(),
    )
    feedbacks = (
        Feedback.objects.select_related("author")
        .prefetch_related("vendor_tickets")
        .annotate(vendor_ref=Min("vendor_tickets__ref"), status_rank=status_rank)
    )

    # Staff sees everything by default; other users see their own feedbacks (and can widen the filter).
    author = request.GET.get("author", "" if request.user.is_staff else "me")
    if author == "me":
        feedbacks = feedbacks.filter(author=request.user)
    elif author.isdigit():
        feedbacks = feedbacks.filter(author_id=author)

    type_ = request.GET.get("type", "")
    if type_:
        feedbacks = feedbacks.filter(type=type_)

    status = request.GET.get("status", "")
    if status in FEEDBACK_STATUS_BY_CODE:
        feedbacks = feedbacks.filter(status=status)

    # Closed tickets (final statuses) are hidden by default; an explicit status filter wins over the checkbox.
    # The form always sends hide_closed (hidden "0" then checkbox "1"): absent means first visit = hidden.
    hide_closed = request.GET.get("hide_closed", "1") == "1"
    if hide_closed and not status:
        feedbacks = feedbacks.exclude(status__in=[s.code for s in FEEDBACK_STATUSES if s.is_final])

    # Shortcut for the daily triage: untouched bugs. Combines with the other filters.
    new_bugs = request.GET.get("new_bugs") == "1"
    if new_bugs:
        feedbacks = feedbacks.filter(status=NEW, type=FeedbackType.BUG)

    page = request.GET.get("page", "")
    if page:
        feedbacks = feedbacks.filter(page=page)
    tab = request.GET.get("tab", "")
    if tab:
        feedbacks = feedbacks.filter(tab=tab)
    pages, tabs = distinct_page_and_tab_values(request, Feedback, page)

    q = request.GET.get("q", "").strip()
    if q:
        # The stored values are French names: the English names are searched through the reference lists.
        feedbacks = feedbacks.filter(
            Q(page__icontains=q)
            | Q(page__in=names_matching_english(request, Page, q))
            | Q(tab__icontains=q)
            | Q(tab__in=names_matching_english(request, Tab, q))
            | Q(article_id__icontains=q)
            | Q(description__icontains=q)
        )

    sort = request.GET.get("sort", "date")
    if sort not in SORT_FIELDS:
        sort = "date"
    order = "asc" if request.GET.get("order") == "asc" else "desc"
    feedbacks = feedbacks.order_by(("-" if order == "desc" else "") + SORT_FIELDS[sort], "-pk")

    base_query = request.GET.copy()
    base_query.pop("sort", None)
    base_query.pop("order", None)

    return render(
        request,
        "tracker/feedback_list.html",
        {
            "feedbacks": list(feedbacks),
            "statuses": FEEDBACK_STATUSES,
            "types": FeedbackType.choices,
            "filters": {
                "author": author,
                "type": type_,
                "status": status,
                "q": q,
                "page": page,
                "tab": tab,
                "hide_closed": hide_closed,
                "new_bugs": new_bugs,
            },
            "pages": pages,
            "tabs": tabs,
            "authors": get_user_model().objects.filter(feedbacks__isnull=False).distinct().order_by("username"),
            "sort": sort,
            "order": order,
            "base_query": base_query.urlencode(),
        },
    )


def _copy_source(request):
    """Feedback to copy (`copy` parameter): any logged-in user can copy any feedback."""
    pk = request.GET.get("copy") or request.POST.get("copy") or ""
    return Feedback.objects.filter(pk=pk).first() if pk.isdigit() else None


@login_required
def feedback_create(request):
    """New feedback, optionally prefilled from `?copy=<id>` (fields and attachments by reference, no comments)."""
    source = _copy_source(request)
    kept_ids = set(request.POST.getlist("copy_attachment")) if request.method == "POST" else None

    if request.method == "POST":
        form = FeedbackForm(request.POST, request.FILES)
        if form.is_valid():
            data = form.cleaned_data
            files = data.pop("files")
            feedback = services.create_feedback(
                author=request.user,
                files=files,
                source=source,
                copied_attachment_ids=kept_ids if source else (),
                **data,
            )
            messages.success(request, _("Ticket #%(pk)s created.") % {"pk": feedback.pk})
            return redirect("feedback_detail", pk=feedback.pk)
    else:
        feedback_type = request.GET.get("type", "")
        initial = {"type": feedback_type if feedback_type in FeedbackType.values else FeedbackType.BUG}
        if source:
            initial.update(
                type=source.type,
                page=source.page,
                tab=source.tab,
                article_id=source.article_id,
                description=source.description,
            )
            messages.info(
                request,
                _(
                    "Copy of ticket #%(pk)s: fields, description and attachments copied "
                    "(comments and history not copied)."
                )
                % {"pk": source.pk},
            )
        form = FeedbackForm(initial=initial)

    copied_attachments = [
        {"attachment": a, "checked": kept_ids is None or str(a.pk) in kept_ids}
        for a in (source.attachments.all() if source else [])
    ]
    return render(
        request,
        "tracker/feedback_form.html",
        {
            "form": form,
            "source": source,
            "copied_attachments": copied_attachments,
            "my_feedbacks": Feedback.objects.filter(author=request.user),
        },
    )


@staff_required
def feedback_edit(request, pk):
    """Staff edits type, page, tab and article of a feedback; each changed field is traced. Description is read-only."""
    feedback = get_object_or_404(Feedback, pk=pk)
    if request.method == "POST":
        before = Feedback.objects.get(pk=pk)  # the form mutates `feedback`: keep an untouched copy to diff against
        form = FeedbackStaffForm(request.POST, instance=feedback)
        if form.is_valid():
            changes = services.save_changes(before, form.instance, request.user)
            if changes:
                messages.success(
                    request, _("Ticket #%(pk)s modified (%(changes)s change(s)).") % {"pk": pk, "changes": changes}
                )
            else:
                messages.info(request, _("No changes."))
            return redirect("feedback_detail", pk=pk)
    else:
        form = FeedbackStaffForm(instance=feedback)
    return render(request, "tracker/feedback_edit.html", {"form": form, "feedback": feedback})


@login_required
def feedback_detail(request, pk):
    feedback = get_object_or_404(Feedback.objects.select_related("author"), pk=pk)
    return _render_detail(request, feedback)


def _triage_form(feedback, **extra_initial):
    """Triage form prefilled with the current state; `state` is the optimistic-locking token."""
    return TriageForm(
        initial={
            "status": feedback.status,
            "closure_reason": feedback.closure_reason,
            "vendor_tickets": feedback.vendor_tickets.all(),
            "state": services.triage_state(feedback),
            **extra_initial,
        }
    )


def _render_detail(request, feedback, retest_comment="", triage_form=None, status=200):
    if request.user.is_staff and triage_form is None:
        triage_form = _triage_form(feedback)
    return render(
        request,
        "tracker/feedback_detail.html",
        {
            "feedback": feedback,
            "triage_form": triage_form,
            "vendor_tickets": feedback.vendor_tickets.all(),
            "attachments": feedback.attachments.all(),
            "timeline": build_timeline(feedback),
            "comment_form": CommentForm(),
            "retest_open": rules.retest_is_open(feedback, request.user),
            "retest_comment": retest_comment,
            "can_add_attachments": can_add_attachments(request.user, feedback),
            "back_url": request.session.get("feedback_list_url") or reverse("feedback_list"),
        },
        status=status,
    )


@login_required
@require_POST
def retest(request, pk):
    """Rule T2: the author or staff answers a retest request (403 otherwise)."""
    feedback = get_object_or_404(Feedback.objects.select_related("author"), pk=pk)
    comment = request.POST.get("comment", "")
    try:
        status = services.answer_retest(feedback, request.user, request.POST.get("answer"), comment)
    except ValueError as error:
        messages.error(request, str(error))
        return _render_detail(request, feedback, retest_comment=comment)
    messages.success(request, _("Retest saved: %(status)s.") % {"status": FEEDBACK_STATUS_BY_CODE[status].label})
    return redirect("feedback_detail", pk=pk)


@staff_required
@require_POST
def feedback_triage(request, pk):
    """Staff triage: status, closure reason, vendor ticket links and public explanation, in one traced update."""
    feedback = get_object_or_404(Feedback.objects.select_related("author"), pk=pk)
    form = TriageForm(request.POST)
    if not form.is_valid():
        messages.error(request, _("Invalid triage: check the fields."))
        return _render_detail(request, feedback, triage_form=form)
    data = form.cleaned_data
    try:
        services.triage(
            feedback,
            request.user,
            status=data["status"],
            closure_reason=data["closure_reason"],
            explanation=data["explanation"],
            vendor_tickets=data["vendor_tickets"],
            expected_state=data["state"],
        )
    except services.StaleStateError:
        feedback.refresh_from_db()
        messages.error(
            request,
            _(
                "This ticket was modified in the meantime: nothing was saved. "
                "Check the current state then try again (your explanation is kept)."
            ),
        )
        triage_form = _triage_form(feedback, explanation=data["explanation"])
        return _render_detail(request, feedback, triage_form=triage_form, status=409)
    message = _("Ticket updated.")
    if feedback.status != data["status"]:  # rule T1 moved the status after the vendor link was added
        label = FEEDBACK_STATUS_BY_CODE[feedback.status].label
        message += " " + _("The ticket moves to “%(status)s”.") % {"status": label}
    messages.success(request, message)
    return redirect("feedback_detail", pk=pk)


@login_required
@require_POST
def add_comment(request, pk):
    """Any logged-in user can comment on any feedback."""
    feedback = get_object_or_404(Feedback, pk=pk)
    form = CommentForm(request.POST)
    if form.is_valid():
        services.add_comment(feedback, request.user, form.cleaned_data["text"])
    else:
        messages.error(request, _("The comment is empty."))
    return redirect("feedback_detail", pk=pk)
