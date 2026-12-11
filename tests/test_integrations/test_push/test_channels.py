"""The push channel, asserted through the sends made to each subscription."""

import json
import logging

import pytest
import requests
from django.templatetags.static import static
from django.urls import reverse
from generic_notifications import send_notification
from generic_notifications.models import (
    NotificationFrequencyPreference,
    NotificationTypeChannelPreference,
)
from mvp.config import MVP_CONFIG
from push_notifications.exceptions import WebPushError
from push_notifications.models import WebPushDevice

from demo.notifications import NewFollower, ReplyReceived, SecurityNotice
from mvp_community.integrations.push.channels import PushChannel
from tests.factories import PushSubscriptionFactory, UserFactory


def subscribe(user, endpoint, **fields):
    """Store a push subscription for ``user``."""
    return PushSubscriptionFactory(user=user, registration_id=endpoint, **fields)


@pytest.fixture
def sent(monkeypatch):
    """Record each payload sent, keyed by the subscription's endpoint."""
    sends = []

    def record(self, message, **kwargs):
        sends.append((self.registration_id, message))

    monkeypatch.setattr(WebPushDevice, "send_message", record)
    return sends


def notify(person, **fields):
    return send_notification(
        person,
        ReplyReceived,
        subject=fields.pop("subject", "Anna replied"),
        text=fields.pop("text", "Try the second exercise first."),
        **fields,
    )


class TestPushChannel:
    def test_it_sends_one_payload_to_each_active_subscription(
        self, person, sent
    ) -> None:
        subscribe(person, "https://push.example/one")
        subscribe(person, "https://push.example/two")

        notify(person)

        assert sorted(endpoint for endpoint, _ in sent) == [
            "https://push.example/one",
            "https://push.example/two",
        ]

    def test_an_inactive_subscription_gets_nothing(self, person, sent) -> None:
        subscribe(person, "https://push.example/off", active=False)
        subscribe(person, "https://push.example/on")

        notify(person)

        assert [endpoint for endpoint, _ in sent] == ["https://push.example/on"]

    def test_another_persons_subscription_gets_nothing(self, person, sent) -> None:
        subscribe(UserFactory(), "https://push.example/theirs")
        subscribe(person, "https://push.example/mine")

        notify(person)

        assert [endpoint for endpoint, _ in sent] == ["https://push.example/mine"]

    def test_the_payload_carries_the_title_body_and_the_open_view_path(
        self, person, sent
    ) -> None:
        subscribe(person, "https://push.example/one")

        notification = notify(person)

        payload = json.loads(sent[0][1])
        assert payload["title"] == "Anna replied"
        assert payload["body"] == "Try the second exercise first."
        assert payload["url"] == reverse(
            "mvp_community_notifications:open", args=[notification.pk]
        )

    def test_a_long_body_is_cut(self, person, sent) -> None:
        subscribe(person, "https://push.example/one")

        notify(person, text="word " * 200)

        assert len(json.loads(sent[0][1])["body"]) <= 400

    def test_a_person_with_push_off_for_the_type_gets_nothing(
        self, person, sent
    ) -> None:
        subscribe(person, "https://push.example/one")
        NotificationTypeChannelPreference.objects.create(
            user=person,
            notification_type=ReplyReceived.key,
            channel=PushChannel.key,
            enabled=False,
        )

        notify(person)

        assert sent == []

    def test_a_type_set_to_a_daily_digest_is_still_pushed_at_once(
        self, person, sent
    ) -> None:
        subscribe(person, "https://push.example/one")
        NotificationFrequencyPreference.objects.create(
            user=person, notification_type=ReplyReceived.key, frequency="daily"
        )

        notify(person)

        assert len(sent) == 1

    @pytest.mark.parametrize(
        "error",
        [WebPushError("gone"), requests.Timeout("slow")],
        ids=["WebPushError", "Timeout"],
    )
    def test_a_failing_subscription_does_not_stop_the_next(
        self, person, monkeypatch, caplog, error
    ) -> None:
        subscribe(person, "https://push.example/bad")
        subscribe(person, "https://push.example/good")
        delivered = []

        def send(self, message, **kwargs):
            if self.registration_id.endswith("bad"):
                raise error
            delivered.append(self.registration_id)

        monkeypatch.setattr(WebPushDevice, "send_message", send)

        with caplog.at_level(logging.WARNING):
            notify(person)

        assert delivered == ["https://push.example/good"]
        assert [record.levelno for record in caplog.records] == [logging.WARNING]

    def test_the_payload_is_written_in_the_recipients_language(
        self, person, sent, monkeypatch
    ) -> None:
        from django.utils import translation
        from generic_notifications.models import Notification

        subscribe(person, "https://push.example/one")
        languages = []
        original = Notification.get_subject

        def get_subject(self):
            languages.append(translation.get_language())
            return original(self)

        monkeypatch.setattr(Notification, "get_subject", get_subject)
        monkeypatch.setattr(PushChannel, "recipient_language", lambda self, user: "fr")

        notify(person)

        assert languages == ["fr"]

    def test_the_recipients_language_is_the_sites(self, settings, person) -> None:
        settings.LANGUAGE_CODE = "de"

        assert PushChannel().recipient_language(person) == "de"


def no_site_icon(request, height, theme):
    """Stand in for a brand icon resolver that finds no icon."""
    return ""


class TestPushIcon:
    @pytest.fixture
    def icon(self, person, sent):
        subscribe(person, "https://push.example/one")

        def pushed_icon():
            notify(person)
            return json.loads(sent[-1][1]).get("icon")

        return pushed_icon

    def test_the_project_s_static_icon_is_sent_as_an_absolute_url(
        self, icon, settings
    ) -> None:
        settings.MVP_COMMUNITY_PUSH_ICON = "demo/push-icon.png"

        sent_icon = icon()

        assert sent_icon.startswith(("http://", "https://"))
        assert sent_icon.endswith(static("demo/push-icon.png"))

    def test_an_icon_given_as_a_url_is_sent_unchanged(self, icon, settings) -> None:
        settings.MVP_COMMUNITY_PUSH_ICON = "https://cdn.example.org/icon.png"

        assert icon() == "https://cdn.example.org/icon.png"

    def test_the_notification_type_s_icon_wins(
        self, icon, settings, monkeypatch
    ) -> None:
        settings.MVP_COMMUNITY_PUSH_ICON = "demo/push-icon.png"
        monkeypatch.setattr(
            ReplyReceived,
            "push_icon",
            "https://cdn.example.org/reply.png",
            raising=False,
        )

        assert icon() == "https://cdn.example.org/reply.png"

    def test_without_a_setting_the_site_s_icon_is_sent(self, icon, settings) -> None:
        del settings.MVP_COMMUNITY_PUSH_ICON

        sent_icon = icon()

        assert sent_icon.startswith(("http://", "https://"))
        assert sent_icon.endswith(static("brand/icon.svg"))

    def test_without_a_setting_or_a_site_icon_no_icon_is_sent(
        self, icon, settings, monkeypatch
    ) -> None:
        del settings.MVP_COMMUNITY_PUSH_ICON
        monkeypatch.setitem(
            MVP_CONFIG["brand"],
            "icon_resolver",
            "tests.test_integrations.test_push.test_channels.no_site_icon",
        )

        assert icon() is None


class TestPushImageAndButtons:
    @pytest.fixture
    def pushed(self, person, sent):
        subscribe(person, "https://push.example/one")

        def push(notification_type=ReplyReceived, **fields):
            send_notification(
                person, notification_type, subject="Anna replied", **fields
            )
            return json.loads(sent[-1][1])

        return push

    def test_a_static_path_from_the_type_is_sent_as_an_absolute_image(
        self, pushed
    ) -> None:
        image = pushed(metadata={"image": "demo/push/walk.jpg"})["image"]

        assert image.startswith(("http://", "https://"))
        assert image.endswith(static("demo/push/walk.jpg"))

    def test_an_image_given_as_a_url_is_sent_unchanged(self, pushed) -> None:
        url = "https://cdn.example.org/walk.jpg"

        assert pushed(metadata={"image": url})["image"] == url

    def test_a_notification_the_type_gives_no_image_for_has_none(self, pushed) -> None:
        assert "image" not in pushed()

    def test_the_buttons_the_type_names_are_sent_in_order(self, pushed) -> None:
        assert pushed()["actions"] == [
            {"action": "open", "title": "Open"},
            {"action": "mark_read", "title": "Mark as read"},
        ]

    def test_a_link_button_is_sent_with_its_address(self, pushed) -> None:
        link = pushed(NewFollower, url="/people/3/")["actions"][0]

        assert (link["action"], link["url"]) == ("link", "/people/3/")

    def test_each_notification_has_its_own_tag(self, pushed, person) -> None:
        first = pushed()["tag"]
        second = pushed()["tag"]

        assert first != second

    def test_the_read_address_marks_this_notification_read(
        self, pushed, client, person
    ) -> None:
        read_url = pushed()["read_url"]

        client.post(read_url)

        assert person.notifications.get().read is not None

    def test_a_type_with_no_image_and_no_buttons_sends_neither(self, pushed) -> None:
        message = pushed(SecurityNotice)

        assert "image" not in message
        assert "actions" not in message

    def test_a_type_whose_image_code_fails_still_pushes_without_it(
        self, pushed, monkeypatch
    ) -> None:
        def fail(self, notification):
            raise RuntimeError("no image")

        monkeypatch.setattr(ReplyReceived, "get_push_image", fail, raising=False)

        message = pushed()

        assert "image" not in message
        assert message["title"] == "Anna replied"

    def test_a_type_whose_buttons_code_fails_still_pushes_without_them(
        self, pushed, monkeypatch
    ) -> None:
        def fail(self, notification):
            raise RuntimeError("no buttons")

        monkeypatch.setattr(ReplyReceived, "get_push_actions", fail, raising=False)

        assert "actions" not in pushed()

    def test_a_link_button_to_another_site_is_left_off_and_the_rest_sent(
        self, pushed
    ) -> None:
        message = pushed(NewFollower, url="https://other.example/x")

        assert [button["action"] for button in message["actions"]] == ["mark_read"]
