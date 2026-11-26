import pytest
from django.conf import settings
from django.urls import reverse

from tracker.models import Feedback, Page, Tab

from .factories import FeedbackFactory, StaffFactory, UserFactory, VendorTicketFactory

pytestmark = pytest.mark.django_db

FR_PAGE, EN_PAGE = "Référentiel produits / Articles fabriqués", "Products / Manufactured items"
FR_TAB, EN_TAB = "Fiche", "Form"


@pytest.fixture(autouse=True)
def reference_lists():
    Page.objects.create(name=FR_PAGE, name_en=EN_PAGE)
    Page.objects.create(name="Rapports / Task Report")  # no English name: shown as is in both languages
    Tab.objects.create(name=FR_TAB, name_en=EN_TAB)


@pytest.fixture
def english(client):
    client.cookies[settings.LANGUAGE_COOKIE_NAME] = "en"
    return client


def _get(client, name, *args, **params):
    return client.get(reverse(name, args=args), params).content.decode()


# --- Display in the active language (the stored value stays French) ---


def test_feedback_list_shows_french_names_by_default(client):
    FeedbackFactory(page=FR_PAGE, tab=FR_TAB)
    client.force_login(StaffFactory())
    content = _get(client, "feedback_list")
    assert f">{FR_PAGE}<" in content and f">{FR_TAB}<" in content
    assert EN_PAGE not in content


def test_feedback_list_shows_english_names_in_english(english):
    FeedbackFactory(page=FR_PAGE, tab=FR_TAB)
    english.force_login(StaffFactory())
    content = _get(english, "feedback_list")
    assert f">{EN_PAGE}<" in content and f">{EN_TAB}<" in content
    assert f">{FR_PAGE}<" not in content and f">{FR_TAB}<" not in content


def test_filter_options_are_displayed_in_english_but_submit_the_french_name(english):
    FeedbackFactory(page=FR_PAGE, tab=FR_TAB)
    english.force_login(StaffFactory())
    content = _get(english, "feedback_list")
    assert f'<option value="{FR_PAGE}" >{EN_PAGE}</option>' in content
    assert f'<option value="{FR_TAB}" >{EN_TAB}</option>' in content


def test_filtering_by_the_french_value_works_from_the_english_interface(english):
    wanted = FeedbackFactory(page=FR_PAGE)
    FeedbackFactory(page="Rapports / Task Report")
    english.force_login(StaffFactory())
    response = english.get(reverse("feedback_list"), {"page": FR_PAGE})
    assert [f.pk for f in response.context["feedbacks"]] == [wanted.pk]


def test_values_outside_the_reference_lists_are_displayed_as_typed(english):
    FeedbackFactory(page="Typed by hand", tab="")
    english.force_login(StaffFactory())
    assert ">Typed by hand<" in _get(english, "feedback_list")


def test_feedback_detail_shows_english_names_in_english(english):
    feedback = FeedbackFactory(page=FR_PAGE, tab=FR_TAB)
    english.force_login(StaffFactory())
    content = _get(english, "feedback_detail", feedback.pk)
    assert f">{EN_PAGE}<" in content and f">{EN_TAB}<" in content


def test_vendor_ticket_pages_show_english_names_in_english(english):
    ticket = VendorTicketFactory(page=FR_PAGE, tab=FR_TAB)
    feedback = FeedbackFactory(page=FR_PAGE, tab=FR_TAB)
    feedback.vendor_tickets.add(ticket)
    english.force_login(StaffFactory())
    assert f">{EN_PAGE}<" in _get(english, "vendor_ticket_list")
    detail = _get(english, "vendor_ticket_detail", ticket.pk)
    assert EN_PAGE in detail and EN_TAB in detail
    assert FR_PAGE not in detail


# --- Search finds both languages ---


@pytest.mark.parametrize("query", ["manufactured", "fabriqués"])
def test_feedback_search_finds_a_page_by_either_language(client, query):
    wanted = FeedbackFactory(page=FR_PAGE, tab="")
    FeedbackFactory(page="Rapports / Task Report")
    client.force_login(StaffFactory())
    response = client.get(reverse("feedback_list"), {"q": query})
    assert [f.pk for f in response.context["feedbacks"]] == [wanted.pk]


def test_feedback_search_finds_a_tab_by_its_english_name(client):
    wanted = FeedbackFactory(page="Rapports / Task Report", tab=FR_TAB)
    FeedbackFactory(page="Rapports / Task Report", tab="")
    client.force_login(StaffFactory())
    response = client.get(reverse("feedback_list"), {"q": "form"})
    assert [f.pk for f in response.context["feedbacks"]] == [wanted.pk]


@pytest.mark.parametrize("query", ["manufactured", "fabriqués"])
def test_vendor_ticket_search_finds_a_page_by_either_language(client, query):
    wanted = VendorTicketFactory(page=FR_PAGE)
    VendorTicketFactory(page="Rapports / Task Report")
    client.force_login(StaffFactory())
    response = client.get(reverse("vendor_ticket_list"), {"q": query})
    assert [t.pk for t in response.context["tickets"]] == [wanted.pk]


# --- Input: a name typed in English is stored in French ---


def test_names_typed_in_english_are_stored_with_the_french_names(client):
    client.force_login(UserFactory())
    response = client.post(
        reverse("feedback_create"),
        {"type": "bug", "page": EN_PAGE, "tab": EN_TAB.lower(), "description": "Something"},
    )
    assert response.status_code == 302
    feedback = Feedback.objects.get()
    assert (feedback.page, feedback.tab) == (FR_PAGE, FR_TAB)


def test_french_names_and_free_text_are_stored_as_typed(client):
    client.force_login(UserFactory())
    client.post(reverse("feedback_create"), {"type": "bug", "page": FR_PAGE, "tab": "Typed", "description": "One"})
    client.post(reverse("feedback_create"), {"type": "bug", "page": "Typed page", "tab": "", "description": "Two"})
    assert sorted(Feedback.objects.values_list("page", "tab")) == [(FR_PAGE, "Typed"), ("Typed page", "")]


def test_staff_edit_also_converts_english_names(client):
    feedback = FeedbackFactory(page="Typed page")
    client.force_login(StaffFactory())
    client.post(reverse("feedback_edit", args=[feedback.pk]), {"type": "bug", "page": EN_PAGE, "tab": EN_TAB})
    feedback.refresh_from_db()
    assert (feedback.page, feedback.tab) == (FR_PAGE, FR_TAB)
