"""One person's badges, gathered the way the pages show them."""

from datetime import timedelta

import pytest
from django.contrib.auth.models import AnonymousUser
from django.db import connection
from django.test.utils import CaptureQueriesContext
from django.utils import timezone

from mvp_community.contrib.badges.definitions import Tier
from mvp_community.contrib.badges.models import Award, Progress
from mvp_community.contrib.badges.people import PersonBadges
from tests.factories import PostFactory, UserFactory, UUIDUserFactory

LADDER = [Tier(1, "Bronze"), Tier(5, "Silver"), Tier(10, "Gold")]


def award(person, badge, tier=1, days_ago=0, obj=None, **fields):
    """Give a person one tier of a badge, earned some days ago."""
    given = Award.objects.grant(person, badge, tier=tier, obj=obj)
    fields["awarded_at"] = timezone.now() - timedelta(days=days_ago)
    Award.objects.filter(pk=given.pk).update(**fields)
    return given


def queries_for(person, name, viewer=None):
    """Count the queries a fresh gathering runs to read one thing, caches warm.

    Each badge is read as a page reads it, so a query left to run per badge,
    award or object is counted.
    """

    def read():
        people = PersonBadges(person)
        entries = (
            people.featured(viewer) if name == "featured" else getattr(people, name)
        )
        if name == "top_tiers":
            return [tier.name for tier in entries.values()]
        return [
            (
                getattr(entry, "tier", None),
                getattr(entry, "times", None),
                getattr(entry, "earned_for", None),
                getattr(entry, "awarded_by", None),
                getattr(entry, "next_tier", None),
                entry.badge.tiers,
            )
            for entry in entries
        ]

    read()
    with CaptureQueriesContext(connection) as ran:
        read()
    return len(ran)


def hold_badges(define_badge, person, count, prefix):
    """Give a person a mix of badges: tiers earned, progress made, objects.

    Every object is written by the person, so no new account is hashed for it.
    """
    for index in range(count):
        slug = f"{prefix}-{index}"
        match index % 3:
            case 0:
                row = define_badge(slug, tiers=LADDER, secret=index % 2 == 0)
                for tier in (1, 2, 3):
                    award(person, row, tier=tier, days_ago=index, featured=tier == 3)
            case 1:
                row = define_badge(slug, tiers=[10])
                Progress.objects.create(user=person, badge=row, value=2)
            case 2:
                row = define_badge(slug, per_object=True)
                for target in (
                    PostFactory(author=person),
                    PostFactory(author=person),
                    person,
                ):
                    award(person, row, obj=target)


class TestEarned:
    def test_a_badge_held_appears_once_with_its_highest_tier_newest_first(
        self, define_badge, person
    ) -> None:
        ladder = define_badge("ladder", tiers=LADDER)
        solo = define_badge("solo")
        off = define_badge("off")
        award(person, ladder, tier=1, days_ago=5)
        award(person, ladder, tier=2, days_ago=3)
        award(person, solo, days_ago=1)
        award(person, off, days_ago=0)
        off.enabled = False
        off.save()

        earned = PersonBadges(person).earned

        assert [entry.badge.slug for entry in earned] == ["solo", "ladder"]
        assert earned[1].tier.number == 2
        assert earned[1].tier.name == "Silver"
        assert len(earned[1].awards) == 2

    def test_a_badge_is_featured_when_any_tier_is_and_hidden_when_all_are(
        self, define_badge, person
    ) -> None:
        ladder = define_badge("ladder", tiers=LADDER)
        award(person, ladder, tier=1, featured=True, hidden=True)
        award(person, ladder, tier=2, hidden=True)

        entry = PersonBadges(person).earned[0]

        assert (entry.featured, entry.hidden) == (True, True)

    def test_a_badge_shows_its_value_and_the_next_tier_until_the_top(
        self, define_badge, person
    ) -> None:
        ladder = define_badge("ladder", tiers=LADDER)
        Progress.objects.create(user=person, badge=ladder, value=7)
        award(person, ladder, tier=2)

        entry = PersonBadges(person).earned[0]
        assert (entry.value, entry.next_tier.number) == (7, 3)

        award(person, ladder, tier=3)
        assert PersonBadges(person).earned[0].next_tier is None

    def test_a_badge_awarded_by_hand_names_who_awarded_it(
        self, define_badge, person
    ) -> None:
        solo = define_badge("solo")
        staff = UserFactory()
        Award.objects.grant(person, solo, by=staff)

        assert PersonBadges(person).earned[0].awarded_by == staff

    def test_a_per_object_badge_counts_each_award_and_lists_its_objects(
        self, define_badge, person
    ) -> None:
        popular = define_badge("popular", per_object=True)
        older, newer, gone = PostFactory(), PostFactory(), PostFactory()
        award(person, popular, obj=older, days_ago=3)
        award(person, popular, obj=newer, days_ago=1)
        award(person, popular, obj=gone, days_ago=2)
        gone.delete()
        Award.objects.grant(person, popular, by=UserFactory())

        entry = PersonBadges(person).earned[0]

        assert entry.times == 4
        assert entry.earned_for == [newer, older]
        assert entry.next_tier is None

    def test_an_object_keyed_by_a_uuid_is_found(self, define_badge, person) -> None:
        popular = define_badge("popular", per_object=True)
        target = UUIDUserFactory()
        award(person, popular, obj=target)

        assert PersonBadges(person).earned[0].earned_for == [target]


class TestFeatured:
    @pytest.fixture
    def held(self, define_badge, person):
        shown = define_badge("shown")
        quiet = define_badge("quiet")
        hidden = define_badge("hidden")
        secret = define_badge("secret", secret=True)
        award(person, shown, featured=True, days_ago=1)
        award(person, quiet, days_ago=2)
        award(person, hidden, featured=True, hidden=True, days_ago=3)
        award(person, secret, featured=True, days_ago=4)
        return secret

    def test_it_lists_the_featured_badges_that_are_not_hidden(
        self, held, person
    ) -> None:
        slugs = [entry.badge.slug for entry in PersonBadges(person).featured(person)]

        assert slugs == ["shown", "secret"]

    def test_a_secret_badge_is_left_out_for_someone_who_does_not_hold_it(
        self, held, person
    ) -> None:
        stranger = UserFactory()

        for viewer in (stranger, AnonymousUser()):
            slugs = [e.badge.slug for e in PersonBadges(person).featured(viewer)]
            assert slugs == ["shown"]

    def test_a_secret_badge_is_shown_to_someone_who_holds_it(
        self, held, person
    ) -> None:
        holder = UserFactory()
        award(holder, held)

        slugs = [e.badge.slug for e in PersonBadges(person).featured(holder)]

        assert slugs == ["shown", "secret"]

    def test_the_viewer_is_asked_about_only_when_a_featured_badge_is_secret(
        self, held, person, django_assert_num_queries
    ) -> None:
        people = PersonBadges(person)
        assert people.earned  # gathered now, so only the viewer is left to ask
        stranger = UserFactory()

        with django_assert_num_queries(1):
            people.featured(stranger)
        with django_assert_num_queries(0):
            people.featured(person)
        with django_assert_num_queries(0):
            people.featured(AnonymousUser())

    def test_no_query_asks_about_the_viewer_when_no_featured_badge_is_secret(
        self, define_badge, person, django_assert_num_queries
    ) -> None:
        award(person, define_badge("shown"), featured=True)
        people = PersonBadges(person)
        assert people.earned  # gathered now, so only the viewer is left to ask
        stranger = UserFactory()

        with django_assert_num_queries(0):
            people.featured(stranger)


class TestFeaturedLimit:
    def test_a_person_can_feature_more_until_the_limit(
        self, define_badge, person, settings
    ) -> None:
        settings.MVP_COMMUNITY_BADGES = {"featured_limit": 2}
        first, second = define_badge("first"), define_badge("second")
        award(person, first, featured=True)

        assert PersonBadges(person).featured_limit == 2
        assert PersonBadges(person).can_feature_more is True

        award(person, second, featured=True)
        assert PersonBadges(person).can_feature_more is False

    def test_the_limit_is_three_unless_the_project_sets_one(self, person) -> None:
        assert PersonBadges(person).featured_limit == 3


class TestInProgress:
    def test_it_lists_started_badges_with_no_tier_closest_first(
        self, define_badge, person
    ) -> None:
        far = define_badge("far", tiers=[10])
        near = define_badge("near", tiers=[Tier(4), Tier(20)])
        held = define_badge("held", tiers=[10])
        secret = define_badge("secret", tiers=[10], secret=True)
        per_object = define_badge("per-object", per_object=True)
        off = define_badge("off", tiers=[10])
        untouched = define_badge("untouched", tiers=[10])
        for row, value in [(far, 2), (near, 3), (held, 9), (secret, 9)]:
            Progress.objects.create(user=person, badge=row, value=value)
        for row in (per_object, off):
            Progress.objects.create(user=person, badge=row, value=5)
        Progress.objects.create(user=person, badge=untouched, value=0)
        off.enabled = False
        off.save()
        award(person, held)

        started = PersonBadges(person).in_progress

        assert [item.badge.slug for item in started] == ["near", "far"]
        assert [item.value for item in started] == [3, 2]
        assert [item.next_tier.threshold for item in started] == [4, 10]


class TestTopTiers:
    def test_it_maps_each_enabled_badge_to_the_highest_tier_held(
        self, define_badge, person, django_assert_num_queries
    ) -> None:
        ladder = define_badge("ladder", tiers=LADDER)
        solo = define_badge("solo")
        off = define_badge("off", tiers=LADDER)
        for tier in (1, 3):
            award(person, ladder, tier=tier)
        award(person, solo)
        award(person, off, tier=2)
        off.enabled = False
        off.save()

        with django_assert_num_queries(1):
            tops = PersonBadges(person).top_tiers

        assert {badge: tier.name for badge, tier in tops.items()} == {
            ladder.pk: "Gold",
            solo.pk: "Tier 1",
        }


class TestPersonWithNoKey:
    @pytest.mark.parametrize("user", [AnonymousUser(), UserFactory.build()])
    def test_a_person_without_a_key_has_nothing_and_no_query_runs(
        self, user, db, django_assert_num_queries
    ) -> None:
        with django_assert_num_queries(0):
            people = PersonBadges(user)
            nothing = (
                people.earned,
                people.featured(user),
                people.in_progress,
                people.top_tiers,
                people.can_feature_more,
            )

        assert nothing == ([], [], [], {}, True)


class TestQueryCounts:
    def test_the_queries_do_not_grow_with_badges_awards_or_objects(
        self, define_badge
    ) -> None:
        few, many, viewer = UserFactory(), UserFactory(), UserFactory()
        hold_badges(define_badge, few, 3, "few")
        hold_badges(define_badge, many, 30, "many")
        names = ["earned", "in_progress", "top_tiers", "featured"]

        grown = {
            name: (queries_for(few, name, viewer), queries_for(many, name, viewer))
            for name in names
        }

        assert {name: pair for name, pair in grown.items() if pair[0] != pair[1]} == {}
