"""The buttons a push carries, and the address Mark as read posts to."""

import pytest
from django.core import signing
from generic_notifications.models import Notification
from generic_notifications.types import NotificationType

from demo.notifications import ReplyReceived, SecurityNotice
from mvp_community.integrations.push.actions import (
    MARK_READ,
    OPEN,
    READ_SALT,
    LinkAction,
    ReadToken,
    actions_for,
)


class PerNotification(NotificationType):
    key = "per_notification"
    name = "Per notification"
    description = "Chooses its buttons for each notification"
    push_actions = [OPEN]

    def get_push_actions(self, notification):
        return [MARK_READ] if notification.text else []


class TestActionsFor:
    def test_a_type_with_no_buttons_gives_none(self, notification) -> None:
        assert actions_for(SecurityNotice, notification) == []

    def test_a_push_for_a_type_that_is_gone_gives_none(self, notification) -> None:
        assert actions_for(None, notification) == []

    def test_a_type_gives_the_buttons_it_names(self, notification) -> None:
        assert actions_for(ReplyReceived, notification) == [OPEN, MARK_READ]

    def test_at_most_two_buttons_are_given(self, notification) -> None:
        class Crowded(NotificationType):
            key = "crowded"
            name = "Crowded"
            description = "Names three buttons"
            push_actions = [OPEN, MARK_READ, LinkAction("More", "/more/")]

        assert actions_for(Crowded, notification) == [OPEN, MARK_READ]

    def test_a_type_chooses_its_buttons_for_each_notification(
        self, notification
    ) -> None:
        assert actions_for(PerNotification, notification) == [MARK_READ]

        notification.text = ""

        assert actions_for(PerNotification, notification) == []


class TestPayload:
    def test_a_button_says_which_kind_it_is_and_its_title(self, notification) -> None:
        assert MARK_READ.payload(notification) == {
            "action": "mark_read",
            "title": "Mark as read",
        }

    def test_a_link_button_carries_the_address_it_opens(self, notification) -> None:
        link = LinkAction("View profile", "/people/")

        assert link.payload(notification) == {
            "action": "link",
            "title": "View profile",
            "url": "/people/",
        }

    def test_a_link_button_asks_a_callable_for_the_address(self, notification) -> None:
        link = LinkAction("Open", lambda given: f"/n/{given.pk}/")

        assert link.payload(notification)["url"] == f"/n/{notification.pk}/"


class TestLinkAddress:
    @pytest.mark.parametrize(
        "url", ["https://other.example/", "javascript:alert(1)", "//other.example/"]
    )
    def test_an_address_that_is_not_a_path_of_the_site_is_refused(
        self, notification, url
    ) -> None:
        with pytest.raises(ValueError):
            LinkAction("Away", url).payload(notification)


class TestReadToken:
    def test_it_names_the_notification_and_its_recipient(self, notification) -> None:
        token = ReadToken.sign(notification)

        assert ReadToken.read(token) == (notification.pk, notification.recipient_id)

    def test_it_names_a_recipient_whose_key_is_a_uuid(self, uuid_person) -> None:
        # The suite's notifications table keys recipients by number, so this
        # one is never saved.
        notification = Notification(pk=7, recipient_id=uuid_person.pk)

        token = ReadToken.sign(notification)

        assert ReadToken.read(token) == (7, uuid_person.pk)

    def test_a_token_carrying_a_numeric_key_still_reads(self, notification) -> None:
        # Pushes sent before keys were signed as text carry the number.
        token = signing.dumps(
            {"n": notification.pk, "u": notification.recipient_id}, salt=READ_SALT
        )

        assert ReadToken.read(token) == (notification.pk, notification.recipient_id)

    def test_a_signed_key_the_user_model_cannot_hold_reads_as_nothing(
        self, notification
    ) -> None:
        token = signing.dumps(
            {"n": notification.pk, "u": "not-a-number"}, salt=READ_SALT
        )

        assert ReadToken.read(token) is None

    def test_a_forged_token_reads_as_nothing(self, notification) -> None:
        assert ReadToken.read("not-a-token") is None
