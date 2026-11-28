import pytest
from django.test import override_settings
from django.urls import reverse

from tests.tracker.factories import FeedbackFactory, UserFactory

pytestmark = pytest.mark.django_db


@override_settings(ATTACHMENT_MAX_MB=7)
def test_create_form_shows_the_attachment_size_limit(client):
    client.force_login(UserFactory())
    content = client.get(reverse("feedback_create")).content.decode()
    assert "Taille maximale : 7 Mo" in content


@override_settings(ATTACHMENT_MAX_MB=7)
def test_detail_shows_the_limit_to_whoever_can_add_attachments(client):
    feedback = FeedbackFactory()
    client.force_login(feedback.author)
    content = client.get(reverse("feedback_detail", args=[feedback.pk])).content.decode()
    assert "Taille maximale : 7 Mo" in content


def test_default_limit_is_50_mb(client):
    client.force_login(UserFactory())
    assert "Taille maximale : 50 Mo" in client.get(reverse("feedback_create")).content.decode()
