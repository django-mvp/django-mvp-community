"""The "Badge earned" notification, for a project with badges and notifications."""

import re

import pytest
from django.urls import reverse
from generic_notifications.channels import EmailChannel, WebsiteChannel
from generic_notifications.models import Notification
from generic_notifications.registry import registry

from mvp_community.contrib import badges
from mvp_community.contrib.badges.models import Award
from mvp_community.contrib.badges.signals import badge_awarded
from mvp_community.integrations.notifications import badges as integration
from tests.factories import UserFactory

PREFERENCES_URL = reverse("mvp_community_notifications:preferences")


@pytest.fixture
def staff(db):
    return UserFactory(is_staff=True)


@pytest.fixture
def earn(django_capture_on_commit_callbacks):
    """Give a person a tier, running what waits for the commit."""

    def give(person, badge, tier=1, backfill=False):
        with django_capture_on_commit_callbacks(execute=True):
            return Award.objects.grant(person, badge, tier=tier, backfill=backfill)

    return give


def sent_to(person) -> list[Notification]:
    return list(
        Notification.objects.filter(recipient=person, notification_type="badge_earned")
    )


def toggle(page: str, name: str) -> str:
    match = re.search(rf"<input[^>]*name=\"{re.escape(name)}\"[^>]*>", page)
    return match.group(0) if match else ""


class TestTheType:
    def test_it_is_registered_under_its_key(self) -> None:
        assert registry.get_type("badge_earned") is integration.BadgeEarned

    def test_it_is_listed_on_the_preferences_page_for_each_channel(
        self, client, signed_in
    ) -> None:
        page = client.get(PREFERENCES_URL).content.decode()

        assert all(
            toggle(page, f"badge_earned__{channel.key}")
            for channel in registry.get_all_channels()
        )


class TestTheNotification:
    def test_a_badge_earned_notifies_the_person_once(
        self, define_badge, person, earn
    ) -> None:
        badge = define_badge("helper", name="Helper", description="Helps out")

        earn(person, badge)

        (notification,) = sent_to(person)
        assert str(badge.display_name) in notification.subject
        assert notification.text == "Helps out"
        assert notification.url == reverse("mvp_community_badges:mine")

    def test_a_badge_with_several_tiers_names_the_tier(
        self, define_badge, person, earn
    ) -> None:
        badge = define_badge("helper", name="Helper", tiers=[1, 5])

        earn(person, badge, tier=2)

        (notification,) = sent_to(person)
        assert str(badge.tier(2)) in notification.subject

    def test_a_badge_with_one_tier_leaves_the_tier_out(
        self, define_badge, person, earn
    ) -> None:
        badge = define_badge("helper", name="Helper")

        earn(person, badge)

        (notification,) = sent_to(person)
        assert str(badge.tier(1)) not in notification.subject

    def test_each_tier_earned_is_a_notification(
        self, define_badge, person, earn
    ) -> None:
        badge = define_badge("helper", tiers=[1, 5])

        earn(person, badge, tier=1)
        earn(person, badge, tier=2)

        assert len(sent_to(person)) == 2

    def test_an_award_by_hand_notifies(
        self, define_badge, person, staff, django_capture_on_commit_callbacks
    ) -> None:
        define_badge("helper")

        with django_capture_on_commit_callbacks(execute=True):
            badges.award(person, "helper", by=staff)

        assert len(sent_to(person)) == 1

    def test_a_check_that_finds_a_tier_notifies(
        self, define_badge, person, django_capture_on_commit_callbacks
    ) -> None:
        define_badge("helper", tiers=[1, 5], measure=lambda self, user: 1)

        with django_capture_on_commit_callbacks(execute=True):
            badges.check(person)

        assert len(sent_to(person)) == 1

    def test_a_secret_badge_notifies_its_earner(
        self, define_badge, person, earn
    ) -> None:
        badge = define_badge("hidden", secret=True)

        earn(person, badge)

        assert len(sent_to(person)) == 1

    def test_nobody_else_is_notified(self, define_badge, person, earn) -> None:
        other = UserFactory()

        earn(person, define_badge("helper"))

        assert sent_to(other) == []

    def test_an_award_the_sweep_found_is_not_announced(
        self, define_badge, person, earn
    ) -> None:
        earn(person, define_badge("helper"), backfill=True)

        assert sent_to(person) == []

    def test_a_person_who_turned_it_off_on_a_channel_gets_none_there(
        self, define_badge, person, earn
    ) -> None:
        integration.BadgeEarned.enable_channel(person, WebsiteChannel)
        integration.BadgeEarned.enable_channel(person, EmailChannel)
        integration.BadgeEarned.disable_channel(person, EmailChannel)

        earn(person, define_badge("helper"))

        (notification,) = sent_to(person)
        channels = notification.get_channels()
        assert WebsiteChannel.key in channels
        assert EmailChannel.key not in channels

    def test_a_person_who_turned_it_off_everywhere_gets_none(
        self, define_badge, person, earn
    ) -> None:
        for channel in registry.get_all_channels():
            integration.BadgeEarned.disable_channel(person, channel)

        earn(person, define_badge("helper"))

        assert sent_to(person) == []

    def test_taking_an_award_back_sends_nothing(
        self, define_badge, person, earn
    ) -> None:
        badge = define_badge("helper")
        earn(person, badge)
        Notification.objects.all().delete()

        badges.revoke(Award.objects.filter(user=person))

        assert sent_to(person) == []

    def test_the_address_is_empty_when_the_badges_urls_are_not_included(
        self, define_badge, person, earn, settings
    ) -> None:
        settings.ROOT_URLCONF = "tests.urls_without_badges"

        earn(person, define_badge("helper"))

        assert sent_to(person)[0].url == ""

    def test_connecting_the_receiver_again_sends_once(
        self, define_badge, person, earn
    ) -> None:
        badge_awarded.connect(integration.notify, dispatch_uid=integration.DISPATCH_UID)

        earn(person, define_badge("helper"))

        assert len(sent_to(person)) == 1
