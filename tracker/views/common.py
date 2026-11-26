from functools import wraps

from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied

from ..models import Page, Tab
from ..references import reference_labels


def staff_required(view):
    """Login required, then staff only (403 for a logged-in non-staff user)."""

    @login_required
    @wraps(view)
    def wrapper(request, *args, **kwargs):
        if not request.user.is_staff:
            raise PermissionDenied
        return view(request, *args, **kwargs)

    return wrapper


def can_add_attachments(user, feedback):
    """The feedback's author and staff can add files; removing is staff only."""
    return user.is_staff or feedback.author_id == user.id


def distinct_page_and_tab_values(request, model, page=""):
    """Distinct page and tab values of `model` for list filters, sorted by displayed name (values stay French).

    Tabs are limited to the selected page.
    """
    pages = model.objects.exclude(page="").values_list("page", flat=True)
    tabs = model.objects.exclude(tab="")
    if page:
        tabs = tabs.filter(page=page)
    page_labels = reference_labels(request, Page)
    tab_labels = reference_labels(request, Tab)
    return (
        sorted(set(pages), key=lambda v: page_labels.get(v, v).lower()),
        sorted(set(tabs.values_list("tab", flat=True)), key=lambda v: tab_labels.get(v, v).lower()),
    )
