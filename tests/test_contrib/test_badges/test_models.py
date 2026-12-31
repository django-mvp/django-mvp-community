"""Badges, the awards people earn and the progress they make."""

import pytest
from django.contrib.auth.models import Group
from django.db import IntegrityError, transaction

from mvp_community.contrib import badges
from mvp_community.contrib.badges.models import Award, AwardQuerySet, Badge, Progress
from mvp_community.contrib.badges.signals import badge_awarded, badge_revoked
from tests.factories import AwardFactory, BadgeFactory, GroupFactory, UserFactory


@pytest.fixture
def badge(db):
    return BadgeFactory()


class TestBadge:
    def test_a_badge_from_the_code_reads_the_code_and_one_from_the_admin_does_not(
        self, define_badge, badge
    ) -> None:
        coded = define_badge("coded", name="From code", tiers=[1, 5])

        assert coded.definition is not None
        assert coded.display_name == "From code"
        assert badge.definition is None

    def test_a_badge_left_out_of_the_code_is_still_shown_by_the_row(
        self, define_badge, badge_registry
    ) -> None:
        row = define_badge("gone", name="Remembered", description="Kept")
        badge_registry.definitions.clear()

        assert row.definition is None
        assert (row.display_name, row.display_description) == ("Remembered", "Kept")

    def test_a_badge_from_the_admin_has_one_tier(self, badge) -> None:
        assert [t.number for t in badge.tiers] == [1]
        assert badge.tier(2) is None

    def test_a_tier_is_found_by_its_position(self, define_badge) -> None:
        row = define_badge(tiers=[1, 10])

        assert row.tier(2).threshold == 10
        assert row.tier(0) is None

    def test_recounting_stores_the_number_of_people_holding_it(self, badge) -> None:
        AwardFactory.create_batch(2, badge=badge)
        Badge.objects.filter(pk=badge.pk).update(award_count=9)

        badge.recount()

        badge.refresh_from_db()
        assert badge.award_count == 2


class TestAwardConstraints:
    def test_a_person_cannot_hold_a_tier_twice(self, badge, person) -> None:
        Award.objects.create(user=person, badge=badge, tier=1)

        with pytest.raises(IntegrityError), transaction.atomic():
            Award.objects.create(user=person, badge=badge, tier=1)

    def test_a_person_can_hold_each_tier_once(self, badge, person) -> None:
        Award.objects.create(user=person, badge=badge, tier=1)
        Award.objects.create(user=person, badge=badge, tier=2)

        assert Award.objects.filter(user=person).count() == 2

    def test_a_person_cannot_hold_a_badge_twice_for_the_same_object(
        self, badge, person
    ) -> None:
        group = Group.objects.create(name="Writers")

        def make():
            return Award.objects.create(user=person, badge=badge, earned_for=group)

        make()

        with pytest.raises(IntegrityError), transaction.atomic():
            make()

    def test_one_person_has_one_progress_row_per_badge(self, badge, person) -> None:
        Progress.objects.create(user=person, badge=badge, value=1)

        with pytest.raises(IntegrityError), transaction.atomic():
            Progress.objects.create(user=person, badge=badge, value=2)


class TestGrant:
    def test_a_second_grant_of_the_same_tier_returns_none_and_adds_nothing(
        self, badge, person
    ) -> None:
        first = Award.objects.grant(person, badge)
        second = Award.objects.grant(person, badge)

        assert first is not None
        assert second is None
        assert Award.objects.filter(user=person, badge=badge).count() == 1

    def test_a_second_grant_for_the_same_object_returns_none(
        self, badge, person
    ) -> None:
        group = Group.objects.create(name="Writers")
        other = Group.objects.create(name="Readers")

        first = Award.objects.grant(person, badge, obj=group)
        again = Award.objects.grant(person, badge, obj=group)
        another = Award.objects.grant(person, badge, obj=other)

        assert again is None
        assert {a.earned_for for a in (first, another)} == {group, other}
        assert first.object_id == str(group.pk)

    def test_the_count_moves_on_a_persons_first_award_only(self, badge, person) -> None:
        Award.objects.grant(person, badge, tier=1)
        Award.objects.grant(person, badge, tier=2)
        Award.objects.grant(person, badge, tier=3, obj=Group.objects.create(name="G"))
        badge.refresh_from_db()
        assert badge.award_count == 1

        Award.objects.grant(UserFactory(), badge)
        badge.refresh_from_db()
        assert badge.award_count == 2

    def test_two_first_awards_of_different_tiers_count_the_person_once(
        self, badge, person, monkeypatch
    ) -> None:
        # The second grant has read that the person holds nothing when the first
        # one is made, which is how two requests at the same moment meet.
        real = AwardQuerySet.create
        inner = []

        def create(queryset, **fields):
            if not inner:
                inner.append(None)
                inner[0] = Award.objects.grant(person, badge, tier=1)
            return real(queryset, **fields)

        monkeypatch.setattr(AwardQuerySet, "create", create)

        Award.objects.grant(person, badge, tier=2)

        badge.refresh_from_db()
        assert inner[0] is not None
        assert Award.objects.filter(user=person, badge=badge).count() == 2
        assert badge.award_count == 1

    def test_a_new_tier_takes_the_choice_made_for_the_highest_earlier_one(
        self, badge, person
    ) -> None:
        AwardFactory(user=person, badge=badge, tier=1, featured=False, hidden=True)
        AwardFactory(user=person, badge=badge, tier=2, featured=True, hidden=False)

        award = Award.objects.grant(person, badge, tier=3)

        assert (award.featured, award.hidden) == (True, False)

    def test_a_new_tier_never_takes_the_choice_made_for_another_badge(
        self, badge, person
    ) -> None:
        other = BadgeFactory()
        AwardFactory(user=person, badge=other, tier=1, featured=True, hidden=True)

        award = Award.objects.grant(person, badge, tier=1)

        assert (award.featured, award.hidden) == (False, False)
        badge.refresh_from_db()
        assert badge.award_count == 1

    def test_a_first_award_is_neither_featured_nor_hidden(self, badge, person) -> None:
        award = Award.objects.grant(person, badge)

        assert (award.featured, award.hidden) == (False, False)

    def test_a_grant_by_someone_is_by_hand_and_records_who(self, badge, person) -> None:
        staff = UserFactory()

        award = Award.objects.grant(person, badge, by=staff)

        assert (award.by_hand, award.awarded_by) == (True, staff)

    def test_a_grant_with_nobody_is_not_by_hand(self, badge, person) -> None:
        award = Award.objects.grant(person, badge)

        assert (award.by_hand, award.awarded_by) == (False, None)

    def test_an_award_stays_by_hand_when_the_staff_member_is_deleted(
        self, badge, person
    ) -> None:
        staff = UserFactory()
        award = Award.objects.grant(person, badge, by=staff)

        staff.delete()

        award.refresh_from_db()
        assert (award.by_hand, award.awarded_by) == (True, None)

    def test_the_award_is_announced_once_committed(
        self, badge, person, django_capture_on_commit_callbacks, heard
    ) -> None:
        with heard(badge_awarded) as sent:
            with django_capture_on_commit_callbacks(execute=False) as callbacks:
                award = Award.objects.grant(person, badge, backfill=True)
            assert sent == []

            for callback in callbacks:
                callback()

        assert sent == [{"signal": badge_awarded, "award": award, "backfill": True}]

    def test_a_grant_that_added_nothing_announces_nothing(
        self, badge, person, django_capture_on_commit_callbacks, heard
    ) -> None:
        Award.objects.grant(person, badge)

        with (
            heard(badge_awarded) as sent,
            django_capture_on_commit_callbacks(execute=True),
        ):
            Award.objects.grant(person, badge)

        assert sent == []


class TestRevoke:
    def test_it_deletes_the_awards_and_says_so_for_each(
        self, badge, person, heard
    ) -> None:
        awards = [Award.objects.grant(person, badge, tier=n) for n in (1, 2)]

        with heard(badge_revoked) as sent:
            Award.objects.filter(user=person).revoke()

        assert Award.objects.filter(user=person).count() == 0
        assert {s["award"].pk for s in sent} == {a.pk for a in awards}
        assert all(s["award"].user == person for s in sent)
        assert all(s["award"].badge == badge for s in sent)

    def test_it_recounts_each_badge_it_touched(self, person) -> None:
        one, other = BadgeFactory(), BadgeFactory()
        other_person = UserFactory()
        for held in (one, other):
            Award.objects.grant(person, held)
            Award.objects.grant(other_person, held)

        Award.objects.filter(user=person).revoke()

        counts = dict(
            Badge.objects.filter(pk__in=[one.pk, other.pk]).values_list(
                "pk", "award_count"
            )
        )
        assert counts == {one.pk: 1, other.pk: 1}

    def test_taking_back_what_is_not_held_does_nothing(self, badge, heard) -> None:
        with heard(badge_revoked) as sent:
            Award.objects.none().revoke()

        assert sent == []

    def test_it_returns_how_many_awards_it_took_back(self, badge, person) -> None:
        for tier in (1, 2, 3):
            Award.objects.grant(person, badge, tier=tier)

        assert Award.objects.filter(user=person, tier__gt=1).revoke() == 2


class TestShown:
    def test_it_leaves_out_hidden_awards_and_those_of_disabled_badges(
        self, person
    ) -> None:
        visible = AwardFactory(user=person)
        AwardFactory(user=person, hidden=True)
        AwardFactory(user=person, badge=BadgeFactory(enabled=False))

        assert list(Award.objects.shown()) == [visible]


@pytest.fixture
def staff(db):
    return UserFactory(is_staff=True)


class TestAwardByHand:
    def test_a_person_is_given_the_first_tier_by_hand_and_the_count_moves(
        self, define_badge, person, staff
    ) -> None:
        row = define_badge("helper")

        award = badges.award(person, "helper", by=staff)

        assert (award.tier, award.by_hand, award.awarded_by) == (1, True, staff)
        assert Award.objects.get(user=person, badge=row) == award
        assert Badge.objects.get(pk=row.pk).award_count == 1

    def test_it_announces_the_award_once_committed_as_earned_just_now(
        self, define_badge, person, staff, django_capture_on_commit_callbacks, heard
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

    def test_a_badge_turned_off_returns_none_changes_nothing_and_announces_nothing(
        self, define_badge, person, staff, django_capture_on_commit_callbacks, heard
    ) -> None:
        row = define_badge("helper")
        Badge.objects.filter(pk=row.pk).update(enabled=False)

        with (
            heard(badge_awarded) as sent,
            django_capture_on_commit_callbacks(execute=True),
        ):
            given = badges.award(person, "helper", by=staff)

        assert given is None
        assert sent == []
        assert not Award.objects.filter(user=person).exists()
        assert Badge.objects.get(pk=row.pk).award_count == 0

    def test_a_tier_already_held_returns_none_changes_nothing_and_announces_nothing(
        self, define_badge, person, staff, django_capture_on_commit_callbacks, heard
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


class TestRevokeByHand:
    def test_each_award_is_deleted_announced_and_recounted(
        self, define_badge, person, staff, heard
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


class TestFieldDocumentation:
    def test_every_field_has_help_text_and_a_verbose_name_of_its_own(self) -> None:
        missing = []
        for model in (Badge, Award, Progress):
            for field in model._meta.concrete_fields:
                if field.auto_created:
                    continue
                if not field.help_text:
                    missing.append(f"{model.__name__}.{field.name}: help_text")
                if field._verbose_name is None:
                    missing.append(f"{model.__name__}.{field.name}: verbose_name")

        assert missing == []
