"""Earning a badge as activity, for a project with badges and activity."""

import pytest
from actstream.models import Action
from actstream.registry import registry
from django.urls import reverse

from mvp_community.contrib import badges
from mvp_community.contrib.badges.models import Award, Badge
from mvp_community.contrib.badges.signals import badge_awarded
from mvp_community.integrations.activity import badges as integration
from tests.factories import UserFactory

SITE_URL = reverse("site_activity")
FEED_URL = reverse("feed")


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


def entries() -> list[Action]:
    return list(Action.objects.filter(verb="earned"))


class TestRegistration:
    def test_a_badge_can_be_an_object_of_activity(self) -> None:
        assert Badge in registry

    def test_an_award_is_not_registered(self) -> None:
        # Registering a model adds a relation that deletes its entries with it,
        # which would remove the entry when an award is taken back.
        assert Award not in registry


class TestTheEntry:
    def test_a_badge_earned_is_one_entry(self, define_badge, person, earn) -> None:
        badge = define_badge("helper", name="Helper")

        earn(person, badge)

        (entry,) = entries()
        assert (entry.actor, entry.action_object) == (person, badge)
        assert entry.description == ""

    def test_a_badge_with_several_tiers_names_the_tier(
        self, define_badge, person, earn
    ) -> None:
        badge = define_badge("helper", tiers=[1, 5])

        earn(person, badge, tier=2)

        (entry,) = entries()
        assert entry.description == str(badge.tier(2))

    def test_an_award_by_hand_is_an_entry(
        self, define_badge, person, staff, django_capture_on_commit_callbacks
    ) -> None:
        define_badge("helper")

        with django_capture_on_commit_callbacks(execute=True):
            badges.award(person, "helper", by=staff)

        assert len(entries()) == 1

    def test_an_award_the_sweep_found_is_left_out(
        self, define_badge, person, earn
    ) -> None:
        earn(person, define_badge("helper"), backfill=True)

        assert entries() == []

    def test_a_secret_badge_is_left_out(self, define_badge, person, earn) -> None:
        earn(person, define_badge("hidden", secret=True))

        assert entries() == []

    def test_taking_an_award_back_removes_no_entry(
        self, define_badge, person, earn
    ) -> None:
        earn(person, define_badge("helper"))

        badges.revoke(Award.objects.filter(user=person))

        assert len(entries()) == 1

    def test_connecting_the_receiver_again_records_once(
        self, define_badge, person, earn
    ) -> None:
        badge_awarded.connect(integration.record, dispatch_uid=integration.DISPATCH_UID)

        earn(person, define_badge("helper"))

        assert len(entries()) == 1


class TestInTheFeeds:
    def test_it_is_in_the_site_feed_and_names_the_badge(
        self, client, define_badge, person, earn
    ) -> None:
        badge = define_badge("helper", name="Helper")
        earn(person, badge)

        response = client.get(SITE_URL)

        (entry,) = response.context["page_obj"]
        assert entry.action_object == badge
        assert str(badge.display_name) in response.content.decode()

    def test_it_is_in_the_feed_of_a_person_who_follows_the_earner(
        self, client, signed_in, define_badge, earn, make_follow
    ) -> None:
        earner = UserFactory()
        badge = define_badge("helper", name="Helper")
        make_follow(signed_in, earner)
        earn(earner, badge)

        response = client.get(FEED_URL)

        (entry,) = response.context["page_obj"]
        assert entry.action_object == badge
        assert str(badge.display_name) in response.content.decode()
