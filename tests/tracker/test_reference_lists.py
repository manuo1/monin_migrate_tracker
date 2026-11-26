import pytest
from django.conf import settings
from django.db import connection
from django.test.utils import CaptureQueriesContext
from django.urls import reverse

from tests.tracker.factories import FeedbackFactory, StaffFactory, UserFactory, VendorTicketFactory
from tracker.models import Page, Tab

pytestmark = pytest.mark.django_db

SCRIPT = "tracker/reference_lists.js"


def _urls():
    return {
        "feedback_create": reverse("feedback_create"),
        "feedback_edit": reverse("feedback_edit", args=[FeedbackFactory().pk]),
        "vendor_ticket_create": reverse("vendor_ticket_create"),
        "vendor_ticket_edit": reverse("vendor_ticket_edit", args=[VendorTicketFactory().pk]),
    }


PAGES = ["feedback_create", "feedback_edit", "vendor_ticket_create", "vendor_ticket_edit"]


@pytest.mark.parametrize("page", PAGES)
def test_forms_offer_the_reference_lists_on_page_and_tab_inputs(client, page):
    Page.objects.create(name="Articles")
    Tab.objects.create(name="Adresses")
    client.force_login(StaffFactory())

    content = client.get(_urls()[page]).content.decode()

    page_option = '<option value="Articles" data-label="Articles" data-en="">'
    tab_option = '<option value="Adresses" data-label="Adresses" data-en="">'
    assert f'<datalist id="reference-pages">{page_option}</datalist>' in content
    assert f'<datalist id="reference-tabs">{tab_option}</datalist>' in content
    assert 'list="reference-pages"' in content
    assert 'list="reference-tabs"' in content
    assert SCRIPT in content


def test_datalists_carry_the_displayed_and_the_english_names(client):
    Page.objects.create(name="Articles", name_en="Items")
    client.force_login(UserFactory())

    french = client.get(reverse("feedback_create")).content.decode()
    client.cookies[settings.LANGUAGE_COOKIE_NAME] = "en"
    english = client.get(reverse("feedback_create")).content.decode()

    assert '<option value="Articles" data-label="Articles" data-en="Items">' in french
    assert '<option value="Articles" data-label="Items" data-en="Items">' in english  # the value stays French


def test_reference_values_are_escaped(client):
    Page.objects.create(name='A&B "quoted"')
    client.force_login(UserFactory())
    content = client.get(reverse("feedback_create")).content.decode()
    assert 'value="A&amp;B &quot;quoted&quot;"' in content


def test_context_processor_exposes_both_lists_sorted_by_name(client):
    Page.objects.create(name="Clients")
    Page.objects.create(name="Articles")
    Tab.objects.create(name="Adresses")
    client.force_login(UserFactory())

    response = client.get(reverse("feedback_create"))

    assert [p.name for p in response.context["ref_pages"]] == ["Articles", "Clients"]
    assert [t.name for t in response.context["ref_tabs"]] == ["Adresses"]


def test_staff_flag_drives_the_out_of_list_highlight(client):
    client.force_login(UserFactory())
    assert 'data-staff="false"' in client.get(reverse("feedback_create")).content.decode()

    client.force_login(StaffFactory())
    assert 'data-staff="true"' in client.get(reverse("feedback_create")).content.decode()


def test_each_list_is_loaded_once_per_request(client):
    # Lists and labels share one query per list, whatever the number of rows displayed.
    Page.objects.create(name="Articles")
    Tab.objects.create(name="Adresses")
    for _ in range(3):
        FeedbackFactory(page="Articles", tab="Adresses")
    client.force_login(UserFactory())
    for name in ("feedback_list", "feedback_create"):
        with CaptureQueriesContext(connection) as queries:
            client.get(reverse(name))
        assert len([q for q in queries if "tracker_page" in q["sql"]]) == 1
        assert len([q for q in queries if "tracker_tab" in q["sql"]]) == 1
