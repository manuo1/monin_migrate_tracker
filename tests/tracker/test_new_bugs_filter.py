"""The "new bugs only" checkbox of the feedback list: status new AND type bug, unchecked by default."""

import pytest
from django.urls import reverse

from tracker.choices import FeedbackType
from tracker.statuses import IN_ANALYSIS, NEW

from .factories import FeedbackFactory, StaffFactory

pytestmark = pytest.mark.django_db


@pytest.fixture
def staff(client):
    user = StaffFactory()
    client.force_login(user)
    return user


@pytest.fixture
def feedbacks():
    return {
        "new_bug": FeedbackFactory(status=NEW, type=FeedbackType.BUG),
        "new_suggestion": FeedbackFactory(status=NEW, type=FeedbackType.SUGGESTION),
        "analysed_bug": FeedbackFactory(status=IN_ANALYSIS, type=FeedbackType.BUG),
    }


def _pks(response):
    return {f.pk for f in response.context["feedbacks"]}


def test_unchecked_by_default(client, staff, feedbacks):
    response = client.get(reverse("feedback_list"))
    assert response.context["filters"]["new_bugs"] is False
    assert _pks(response) == {f.pk for f in feedbacks.values()}


def test_checked_keeps_only_new_bugs(client, staff, feedbacks):
    response = client.get(reverse("feedback_list"), {"new_bugs": "1"})
    assert response.context["filters"]["new_bugs"] is True
    assert _pks(response) == {feedbacks["new_bug"].pk}


def test_the_checkbox_keeps_its_state(client, staff):
    html = client.get(reverse("feedback_list"), {"new_bugs": "1"}).content.decode()
    assert 'name="new_bugs" value="1" id="new-bugs" data-autosubmit checked' in html
