from django.conf import settings
from django.utils.functional import SimpleLazyObject

from .models import Page, Tab
from .references import reference_entries, reference_labels


def upload_limits(request):
    """Attachment size limit (in MB) displayed next to the upload fields."""
    return {"attachment_max_mb": settings.ATTACHMENT_MAX_MB}


def reference_lists(request):
    """Page and tab reference lists, available in every template: entries and {French name: displayed name}.

    Evaluated on demand: a template that does not use them triggers no query. Each list is loaded once per request.
    """
    return {
        "ref_pages": SimpleLazyObject(lambda: reference_entries(request, Page)),
        "ref_tabs": SimpleLazyObject(lambda: reference_entries(request, Tab)),
        "ref_page_labels": SimpleLazyObject(lambda: reference_labels(request, Page)),
        "ref_tab_labels": SimpleLazyObject(lambda: reference_labels(request, Tab)),
    }
