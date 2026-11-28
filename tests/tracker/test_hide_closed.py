"""Closed tickets are hidden by default on both lists; the checkbox and an explicit status filter override it."""

import pytest
from django.urls import reverse

from tracker.statuses import CLOSED, NEW, TEST_PASSED, VENDOR_CLOSED, VENDOR_IN_PROGRESS

from .factories import FeedbackFactory, StaffFactory, VendorTicketFactory

pytestmark = pytest.mark.django_db


@pytest.fixture
def staff(client):
    user = StaffFactory()
    client.force_login(user)
    return user


def _feedback_pks(response):
    return {f.pk for f in response.context["feedbacks"]}


def _ticket_pks(response):
    return {t.pk for t in response.context["tickets"]}


@pytest.fixture
def feedbacks():
    return {
        "open": FeedbackFactory(status=NEW),
        "closed": FeedbackFactory(status=CLOSED),
        "passed": FeedbackFactory(status=TEST_PASSED),
    }


def test_feedback_list_hides_final_statuses_by_default(client, staff, feedbacks):
    response = client.get(reverse("feedback_list"))
    assert response.context["filters"]["hide_closed"] is True
    assert _feedback_pks(response) == {feedbacks["open"].pk}


def test_feedback_list_shows_everything_when_unchecked(client, staff, feedbacks):
    response = client.get(reverse("feedback_list"), {"hide_closed": ["0"]})
    assert response.context["filters"]["hide_closed"] is False
    assert _feedback_pks(response) == {f.pk for f in feedbacks.values()}


def test_feedback_list_checked_checkbox_sends_the_last_value(client, staff, feedbacks):
    # The form posts the hidden "0" first, then the checkbox "1" when checked.
    response = client.get(reverse("feedback_list"), {"hide_closed": ["0", "1"]})
    assert _feedback_pks(response) == {feedbacks["open"].pk}


def test_feedback_list_explicit_status_wins_over_the_checkbox(client, staff, feedbacks):
    response = client.get(reverse("feedback_list"), {"status": CLOSED, "hide_closed": ["0", "1"]})
    assert _feedback_pks(response) == {feedbacks["closed"].pk}


def test_vendor_list_hides_closed_by_default(client, staff):
    open_ticket = VendorTicketFactory(status=VENDOR_IN_PROGRESS)
    VendorTicketFactory(status=VENDOR_CLOSED)
    response = client.get(reverse("vendor_ticket_list"))
    assert response.context["filters"]["hide_closed"] is True
    assert _ticket_pks(response) == {open_ticket.pk}


def test_vendor_list_shows_closed_when_unchecked(client, staff):
    open_ticket = VendorTicketFactory(status=VENDOR_IN_PROGRESS)
    closed_ticket = VendorTicketFactory(status=VENDOR_CLOSED)
    response = client.get(reverse("vendor_ticket_list"), {"hide_closed": ["0"]})
    assert _ticket_pks(response) == {open_ticket.pk, closed_ticket.pk}


def test_vendor_list_explicit_status_wins_over_the_checkbox(client, staff):
    VendorTicketFactory(status=VENDOR_IN_PROGRESS)
    closed_ticket = VendorTicketFactory(status=VENDOR_CLOSED)
    response = client.get(reverse("vendor_ticket_list"), {"status": VENDOR_CLOSED, "hide_closed": ["0", "1"]})
    assert _ticket_pks(response) == {closed_ticket.pk}


def test_the_checkbox_is_rendered_checked_by_default(client, staff):
    for name in ("feedback_list", "vendor_ticket_list"):
        html = client.get(reverse(name)).content.decode()
        assert 'name="hide_closed" value="1" id="hide-closed" data-autosubmit checked' in html
