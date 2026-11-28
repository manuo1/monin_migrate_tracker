from django.conf import settings
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db.models import Case, Count, F, IntegerField, Q, Value, When
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.utils.translation import gettext as _
from django.views.decorators.http import require_POST

from .. import services
from ..forms import VendorTicketForm
from ..models import Feedback, Page, Tab, VendorTicket
from ..references import names_matching_english
from ..statuses import (
    FEEDBACK_STATUS_BY_CODE,
    VENDOR_CLOSED,
    VENDOR_IN_PROGRESS,
    VENDOR_STATUS_BY_CODE,
    VENDOR_STATUSES,
)
from .common import distinct_page_and_tab_values, staff_required

# Sortable list columns: URL key -> ORM field.
SORT_FIELDS = {
    "ref": "ref",
    "title": "title",
    "description": "description",
    "page": "page",
    "tab": "tab",
    "status": "status_rank",
    "date": "created_on",
    "feedbacks": "feedback_count",
}


def filtered_vendor_tickets(request):
    """Vendor tickets filtered and sorted from the query string, with the context of the filter bar."""
    # Sort statuses by workflow order (statuses.py), not by alphabetical code; no status comes last.
    status_rank = Case(
        *[When(status=s.code, then=Value(i)) for i, s in enumerate(VENDOR_STATUSES)],
        default=Value(len(VENDOR_STATUSES)),
        output_field=IntegerField(),
    )
    tickets = VendorTicket.objects.prefetch_related("feedbacks").annotate(
        status_rank=status_rank, feedback_count=Count("feedbacks")
    )

    status = request.GET.get("status", "")
    if status == "none":
        tickets = tickets.filter(status="")
    elif status in VENDOR_STATUS_BY_CODE:
        tickets = tickets.filter(status=status)

    # Closed tickets are hidden by default; an explicit status filter wins over the checkbox.
    # The form always sends hide_closed (hidden "0" then checkbox "1"): absent means first visit = hidden.
    hide_closed = request.GET.get("hide_closed", "1") == "1"
    if hide_closed and not status:
        tickets = tickets.exclude(status=VENDOR_CLOSED)

    linked = request.GET.get("linked", "")
    if linked == "no":
        tickets = tickets.filter(feedback_count=0)
    elif linked == "yes":
        tickets = tickets.filter(feedback_count__gt=0)

    page = request.GET.get("page", "")
    if page:
        tickets = tickets.filter(page=page)
    tab = request.GET.get("tab", "")
    if tab:
        tickets = tickets.filter(tab=tab)
    pages, tabs = distinct_page_and_tab_values(request, VendorTicket, page)

    q = request.GET.get("q", "").strip()
    if q:
        # The stored values are French names: the English names are searched through the reference lists.
        tickets = tickets.filter(
            Q(ref__icontains=q)
            | Q(title__icontains=q)
            | Q(description__icontains=q)
            | Q(page__icontains=q)
            | Q(page__in=names_matching_english(request, Page, q))
            | Q(tab__icontains=q)
            | Q(tab__in=names_matching_english(request, Tab, q))
        )

    sort = request.GET.get("sort", "date")
    if sort not in SORT_FIELDS:
        sort = "date"
    order = "asc" if request.GET.get("order") == "asc" else "desc"
    field = F(SORT_FIELDS[sort])
    # NULLs last in both directions, whatever the database (SQLite and PostgreSQL differ by default).
    tickets = tickets.order_by(field.desc(nulls_last=True) if order == "desc" else field.asc(nulls_last=True), "-pk")

    base_query = request.GET.copy()
    base_query.pop("sort", None)
    base_query.pop("order", None)

    return {
        "tickets": list(tickets),
        "statuses": VENDOR_STATUSES,
        "filters": {
            "status": status,
            "linked": linked,
            "q": q,
            "page": page,
            "tab": tab,
            "hide_closed": hide_closed,
        },
        "pages": pages,
        "tabs": tabs,
        "sort": sort,
        "order": order,
        "base_query": base_query.urlencode(),
    }


@login_required
def vendor_ticket_list(request):
    # Remember the list (filters + sort) for the "back" button of the vendor ticket pages.
    request.session["vendor_ticket_list_url"] = request.get_full_path()
    return render(request, "tracker/vendor_ticket_list.html", filtered_vendor_tickets(request))


@login_required
def vendor_ticket_detail(request, pk):
    ticket = get_object_or_404(VendorTicket, pk=pk)
    return render(
        request,
        "tracker/vendor_ticket_detail.html",
        {
            "ticket": ticket,
            "feedbacks": ticket.feedbacks.select_related("author"),
            "events": ticket.events.select_related("author").order_by("-date", "-pk"),
            "statuses": VENDOR_STATUSES,
            "back_url": request.session.get("vendor_ticket_list_url") or reverse("vendor_ticket_list"),
        },
    )


@staff_required
@require_POST
def vendor_ticket_set_status(request, pk):
    """Staff changes the status of a vendor ticket from its detail page (one click, traced like an edit)."""
    ticket = get_object_or_404(VendorTicket, pk=pk)
    status = request.POST.get("status", "")
    if status not in VENDOR_STATUS_BY_CODE:
        messages.error(request, _("Unknown status."))
    elif status == ticket.status:
        messages.info(request, _("No changes."))
    else:
        before = VendorTicket.objects.get(pk=pk)  # the save mutates `ticket`: keep an untouched copy to diff against
        ticket.status = status
        services.save_vendor_ticket(before, ticket, request.user)
        messages.success(request, _("Status updated: %(status)s.") % {"status": VENDOR_STATUS_BY_CODE[status].label})
    return redirect("vendor_ticket_detail", pk=pk)


@staff_required
def vendor_ticket_associate(request, pk):
    """Staff searches vendor tickets (same filters as the list) and links the checked ones to a feedback."""
    feedback = get_object_or_404(Feedback, pk=pk)
    already = set(feedback.vendor_tickets.values_list("pk", flat=True))
    if request.method == "POST":
        ids = [i for i in request.POST.getlist("tickets") if i.isdigit()]
        tickets = list(VendorTicket.objects.filter(pk__in=ids).exclude(pk__in=already))
        if not tickets:
            messages.error(request, _("No Aptean ticket checked."))
            return redirect(request.get_full_path())
        status_before = feedback.status
        services.associate_vendor_tickets(feedback, tickets, request.user)
        message = _("%(count)s Aptean ticket(s) associated with Monin ticket #%(pk)s.") % {
            "count": len(tickets),
            "pk": feedback.pk,
        }
        if feedback.status != status_before:  # rule T1 moved the status when a vendor ticket was linked
            label = FEEDBACK_STATUS_BY_CODE[feedback.status].label
            message += " " + _("The Monin ticket moves to “%(status)s”.") % {"status": label}
        messages.success(request, message)
        return redirect("feedback_detail", pk=pk)
    return render(
        request,
        "tracker/vendor_ticket_associate.html",
        {**filtered_vendor_tickets(request), "feedback": feedback, "already": already},
    )


@staff_required
def vendor_ticket_create(request):
    """
    Staff creates a vendor ticket. With `?feedback=<id>`: form prefilled from that feedback (page, tab, Jira-format
    description, status "in progress", today's date), Jira reference mandatory, and the new ticket is linked to it.
    """
    pk = request.GET.get("feedback", "")
    source = Feedback.objects.filter(pk=pk).first() if pk.isdigit() else None
    initial = {"ref": settings.JIRA_REF_PREFIX}
    if source:
        initial.update(
            page=source.page,
            tab=source.tab,
            title=f"{source.page} {source.tab}".strip(),
            description=services.build_vendor_description(source),
            status=VENDOR_IN_PROGRESS,
            created_on=timezone.localdate(),
        )
    form = VendorTicketForm(request.POST or None, initial=initial, ref_required=source is not None)
    if request.method == "POST" and form.is_valid():
        status_before = source.status if source else None
        ticket = services.create_vendor_ticket(author=request.user, source=source, **form.cleaned_data)
        message = _("Aptean ticket created.")
        if source:
            message = _("Aptean ticket created and linked to Monin ticket #%(pk)s.") % {"pk": source.pk}
            if source.status != status_before:  # rule T1 moved the status when the vendor ticket was linked
                label = FEEDBACK_STATUS_BY_CODE[source.status].label
                message += " " + _("The Monin ticket moves to “%(status)s”.") % {"status": label}
        messages.success(request, message)
        return redirect("vendor_ticket_detail", pk=ticket.pk)
    return render(
        request,
        "tracker/vendor_ticket_create.html",
        {"form": form, "source": source, "jira_form_url": settings.JIRA_CREATE_FORM_URL},
    )


@staff_required
def vendor_ticket_edit(request, pk):
    """Staff edits a vendor ticket; each changed field is traced."""
    ticket = get_object_or_404(VendorTicket, pk=pk)
    if request.method == "POST":
        before = VendorTicket.objects.get(pk=pk)  # the form mutates `ticket`: keep an untouched copy to diff against
        form = VendorTicketForm(request.POST, instance=ticket)
        if form.is_valid():
            changes = services.save_vendor_ticket(before, form.instance, request.user)
            if changes:
                messages.success(request, _("Aptean ticket modified (%(changes)s change(s)).") % {"changes": changes})
            else:
                messages.info(request, _("No changes."))
            return redirect("vendor_ticket_detail", pk=pk)
    else:
        form = VendorTicketForm(instance=ticket)
    return render(request, "tracker/vendor_ticket_edit.html", {"form": form, "ticket": ticket})
