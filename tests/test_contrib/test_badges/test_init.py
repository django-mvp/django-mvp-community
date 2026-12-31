"""The functions a project calls: check, award and revoke."""

from contextlib import contextmanager

import pytest

from mvp_community.contrib import badges
from mvp_community.contrib.badges.models import Award, Badge
from mvp_community.contrib.badges.signals import badge_awarded, badge_revoked
from tests.factories import GroupFactory, UserFactory


@contextmanager
def heard(signal):
    """Collect what a signal is sent with while the block runs."""
    sent = []

    def receiver(sender, **kwargs):
        sent.append(kwargs)

    signal.connect(receiver, weak=False)
    try:
        yield sent
    finally:
        signal.disconnect(receiver)


@pytest.fixture
def staff(db):
    return UserFactory(is_staff=True)


class TestAward:
    def test_a_person_is_given_the_first_tier_by_hand_and_the_count_moves(
        self, define_badge, person, staff
    ) -> None:
        row = define_badge("helper")

        award = badges.award(person, "helper", by=staff)

        assert (award.tier, award.by_hand, award.awarded_by) == (1, True, staff)
        assert Award.objects.get(user=person, badge=row) == award
        assert Badge.objects.get(pk=row.pk).award_count == 1

    def test_it_announces_the_award_once_committed_as_earned_just_now(
        self, define_badge, person, staff, django_capture_on_commit_callbacks
    ) -> None:
        define_badge("helper")

        with (
            heard(badge_awarded) as sent,
            django_capture_on_commit_callbacks(execute=True),
        ):
            award = badges.award(person, "helper", by=staff)

        assert [(s["award"], s["backfill"]) for s in sent] == [(award, False)]

    def test_a_badge_may_be_named_by_its_row(self, define_badge, person, staff) -> None:
        row = define_badge("helper")

        assert badges.award(person, row, by=staff) is not None

    def test_a_tier_already_held_returns_none_changes_nothing_and_announces_nothing(
        self, define_badge, person, staff, django_capture_on_commit_callbacks
    ) -> None:
        row = define_badge("helper")
        badges.award(person, "helper", by=staff)

        with (
            heard(badge_awarded) as sent,
            django_capture_on_commit_callbacks(execute=True),
        ):
            again = badges.award(person, "helper", by=UserFactory())

        assert again is None
        assert sent == []
        assert Award.objects.get(user=person, badge=row).awarded_by == staff
        assert Badge.objects.get(pk=row.pk).award_count == 1

    def test_an_object_already_held_returns_none(
        self, define_badge, person, staff
    ) -> None:
        define_badge("popular", per_object=True)
        group = GroupFactory()
        badges.award(person, "popular", by=staff, obj=group)

        assert badges.award(person, "popular", by=staff, obj=group) is None
        assert Award.objects.filter(user=person).count() == 1

    def test_a_higher_tier_takes_the_choice_made_for_the_earlier_one(
        self, define_badge, person, staff
    ) -> None:
        define_badge("helper", tiers=[1, 10])
        first = badges.award(person, "helper", by=staff)
        Award.objects.filter(pk=first.pk).update(featured=True, hidden=True)

        second = badges.award(person, "helper", by=staff, tier=2)

        assert (second.tier, second.featured, second.hidden) == (2, True, True)

    def test_a_badge_that_does_not_exist_is_an_error(self, person, staff) -> None:
        with pytest.raises(Badge.DoesNotExist):
            badges.award(person, "nothing", by=staff)

    def test_nobody_awarding_is_refused_so_an_award_is_never_hand_made_unrecorded(
        self, define_badge, person
    ) -> None:
        define_badge("helper")

        with pytest.raises(ValueError, match="by"):
            badges.award(person, "helper", by=None)

        assert Award.objects.count() == 0

    def test_a_check_keeps_the_award_though_the_number_does_not_reach_it(
        self, define_badge, person, staff
    ) -> None:
        define_badge("helper", revocable=True, measure=lambda self, user: 0)
        badges.award(person, "helper", by=staff)

        result = badges.check(person)

        assert result.revoked == 0
        assert Award.objects.filter(user=person).count() == 1


class TestRevoke:
    def test_each_award_is_deleted_announced_and_recounted(
        self, define_badge, person, staff
    ) -> None:
        row = define_badge("helper", tiers=[1, 10])
        other = UserFactory()
        for tier in (1, 2):
            badges.award(person, "helper", by=staff, tier=tier)
        badges.award(other, "helper", by=staff)

        with heard(badge_revoked) as sent:
            taken = badges.revoke(Award.objects.filter(user=person))

        assert taken == 2
        assert Award.objects.filter(user=person).count() == 0
        assert [(s["award"].user, s["award"].badge) for s in sent] == [
            (person, row),
            (person, row),
        ]
        assert Badge.objects.get(pk=row.pk).award_count == 1
