"""One-click status change of a vendor ticket from its detail page (staff only, traced like an edit)."""

import pytest
from django.urls import reverse

from tracker.statuses import VENDOR_BLOCKED, VENDOR_IN_PROGRESS, VENDOR_TO_TEST

from .factories import StaffFactory, UserFactory, VendorTicketFactory

pytestmark = pytest.mark.django_db


def _set_status(client, ticket, status):
    return client.post(reverse("vendor_ticket_set_status", args=[ticket.pk]), {"status": status})


def test_staff_changes_the_status_and_it_is_traced(client):
    staff = StaffFactory()
    client.force_login(staff)
    ticket = VendorTicketFactory(status=VENDOR_IN_PROGRESS)

    response = _set_status(client, ticket, VENDOR_TO_TEST)

    assert response.status_code == 302
    assert response.url == reverse("vendor_ticket_detail", args=[ticket.pk])
    ticket.refresh_from_db()
    assert ticket.status == VENDOR_TO_TEST
    event = ticket.events.latest("pk")
    assert event.author == staff


def test_same_status_changes_nothing(client):
    client.force_login(StaffFactory())
    ticket = VendorTicketFactory(status=VENDOR_BLOCKED)
    events_before = ticket.events.count()

    _set_status(client, ticket, VENDOR_BLOCKED)

    assert ticket.events.count() == events_before


def test_unknown_status_is_refused(client):
    client.force_login(StaffFactory())
    ticket = VendorTicketFactory(status=VENDOR_IN_PROGRESS)

    _set_status(client, ticket, "nonsense")

    ticket.refresh_from_db()
    assert ticket.status == VENDOR_IN_PROGRESS


def test_a_non_staff_user_gets_a_403_and_nothing_changes(client):
    client.force_login(UserFactory())
    ticket = VendorTicketFactory(status=VENDOR_IN_PROGRESS)

    assert _set_status(client, ticket, VENDOR_TO_TEST).status_code == 403

    ticket.refresh_from_db()
    assert ticket.status == VENDOR_IN_PROGRESS


def test_anonymous_is_redirected_to_the_login(client):
    ticket = VendorTicketFactory(status=VENDOR_IN_PROGRESS)
    response = _set_status(client, ticket, VENDOR_TO_TEST)
    assert response.status_code == 302
    assert response.url.startswith(reverse("login"))


def test_get_is_not_allowed(client):
    client.force_login(StaffFactory())
    ticket = VendorTicketFactory()
    assert client.get(reverse("vendor_ticket_set_status", args=[ticket.pk])).status_code == 405


def test_the_buttons_are_shown_to_staff_only(client):
    ticket = VendorTicketFactory()
    url = reverse("vendor_ticket_detail", args=[ticket.pk])
    action = reverse("vendor_ticket_set_status", args=[ticket.pk])
    client.force_login(UserFactory())
    assert action not in client.get(url).content.decode()
    client.force_login(StaffFactory())
    assert action in client.get(url).content.decode()
