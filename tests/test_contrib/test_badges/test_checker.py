"""Keeping the stored badges in step with the badges defined in code."""

import json
import subprocess
import sys
from contextlib import contextmanager
from pathlib import Path

import pytest
from django.apps import apps
from django.apps.registry import Apps
from django.contrib.auth.models import AnonymousUser
from django.db import connection
from django.db.models.signals import post_migrate
from django.test.utils import CaptureQueriesContext

from mvp_community.contrib import badges
from mvp_community.contrib.badges.checker import BadgeChecker
from mvp_community.contrib.badges.models import Award, Badge, Progress
from mvp_community.contrib.badges.signals import badge_awarded, badge_revoked
from tests.factories import UserFactory

# A project whose user model is keyed by a UUID from the start, as a host
# project's is. The person's key cannot be swapped in after the models exist.
UUID_PROJECT = """
import json

import django
from django.conf import settings

settings.configure(
    AUTH_USER_MODEL="uuid_users.UUIDUser",
    INSTALLED_APPS=[
        "django.contrib.auth",
        "django.contrib.contenttypes",
        "tests.uuid_users",
        "mvp_community.contrib.badges",
    ],
    DATABASES={
        "default": {"ENGINE": "django.db.backends.sqlite3", "NAME": ":memory:"}
    },
)
django.setup()

from django.contrib.auth import get_user_model
from django.core.management import call_command

from mvp_community.contrib import badges
from mvp_community.contrib.badges.checker import BadgeChecker

@badges.register
class Writer(badges.BadgeDefinition):
    slug = "writer"
    tiers = [1, 2]

    def measure(self, user):
        return 2

call_command("migrate", run_syncdb=True, verbosity=0)
BadgeChecker().sync()
person = get_user_model().objects.create(email="person@example.com")
%s
"""

REPOSITORY = Path(__file__).resolve().parents[3]


def run(script: str) -> dict:
    """Run a script in a fresh interpreter at the repository root.

    Args:
        script: The program to run.

    Returns:
        What it printed on its last line, read as JSON.
    """
    result = subprocess.run(  # noqa: S603 - fixed script, this interpreter
        [sys.executable, "-c", script],
        capture_output=True,
        text=True,
        check=False,
        cwd=REPOSITORY,
    )
    assert result.returncode == 0, result.stderr
    return json.loads(result.stdout.strip().splitlines()[-1])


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
def numbers():
    """What each badge measures, by person: tests change it between checks."""
    return {}


@pytest.fixture
def define_measured(define_badge, numbers):
    """Define a badge whose measure reads ``numbers`` for the person."""

    def define(slug="commenter", **attributes):
        def measure(self, user):
            return numbers.get(user.pk, 0)

        return define_badge(slug, measure=measure, **attributes)

    return define


class TestSync:
    def test_every_defined_badge_gets_an_enabled_row_under_its_slug(
        self, define_badge
    ) -> None:
        row = define_badge(
            "commenter",
            name="Commenter",
            description="Wrote a comment",
            icon="comment",
            secret=True,
        )

        assert row.enabled is True
        assert row.origin == Badge.Origin.CODE
        assert (row.name, row.description, row.icon, row.secret) == (
            "Commenter",
            "Wrote a comment",
            "comment",
            True,
        )

    def test_a_row_follows_the_code_when_it_changes(
        self, define_badge, badge_registry
    ) -> None:
        define_badge("commenter", name="Old", description="Old", icon="a")
        badge_registry.definitions.clear()
        define_badge("commenter", name="New", description="New", icon="b", secret=True)

        row = Badge.objects.get(slug="commenter")

        assert (row.name, row.description, row.icon, row.secret) == (
            "New",
            "New",
            "b",
            True,
        )

    def test_a_row_staff_turned_off_stays_off(self, define_badge) -> None:
        define_badge("commenter")
        Badge.objects.filter(slug="commenter").update(enabled=False)

        BadgeChecker().sync()

        assert Badge.objects.get(slug="commenter").enabled is False

    def test_syncing_again_adds_no_row(self, define_badge) -> None:
        define_badge("commenter")

        BadgeChecker().sync()

        assert Badge.objects.filter(slug="commenter").count() == 1


class TestSyncAfterMigrate:
    def send(self, config, **kwargs):
        post_migrate.send(sender=config, app_config=config, using="default", **kwargs)

    def test_it_makes_the_rows_once_the_tables_exist(self, define_badge) -> None:
        define_badge("commenter")
        Badge.objects.all().delete()

        self.send(apps.get_app_config("mvp_community_badges"), apps=apps)

        assert Badge.objects.filter(slug="commenter").exists()

    def test_it_does_nothing_when_the_migration_state_has_no_badge_model(
        self, define_badge
    ) -> None:
        define_badge("commenter")
        Badge.objects.all().delete()

        self.send(apps.get_app_config("mvp_community_badges"), apps=Apps([]))

        assert Badge.objects.count() == 0


class TestCheckTiers:
    def test_every_tier_reached_is_awarded_and_progress_is_stored(
        self, define_measured, numbers, person, django_capture_on_commit_callbacks
    ) -> None:
        row = define_measured(tiers=[1, 10, 100])
        numbers[person.pk] = 12

        with django_capture_on_commit_callbacks(execute=True):
            result = badges.check(person)

        held = Award.objects.filter(user=person, badge=row)
        assert sorted(held.values_list("tier", flat=True)) == [1, 2]
        assert sorted(a.tier for a in result.awarded) == [1, 2]
        assert Progress.objects.get(user=person, badge=row).value == 12

    def test_checking_again_awards_nothing_and_announces_nothing(
        self, define_measured, numbers, person, django_capture_on_commit_callbacks
    ) -> None:
        define_measured(tiers=[1, 10])
        numbers[person.pk] = 12
        badges.check(person)

        with (
            heard(badge_awarded) as sent,
            django_capture_on_commit_callbacks(execute=True),
        ):
            result = badges.check(person)

        assert result.awarded == []
        assert sent == []
        assert Award.objects.filter(user=person).count() == 2

    def test_jumping_past_every_tier_awards_each_as_its_own_award(
        self, define_measured, numbers, person
    ) -> None:
        define_measured(tiers=[1, 10, 100])
        badges.check(person)
        numbers[person.pk] = 120

        result = badges.check(person)

        assert sorted(a.tier for a in result.awarded) == [1, 2, 3]
        assert Award.objects.filter(user=person).count() == 3

    def test_the_award_is_announced_as_earned_not_found_later(
        self, define_measured, numbers, person, django_capture_on_commit_callbacks
    ) -> None:
        define_measured()
        numbers[person.pk] = 1

        with (
            heard(badge_awarded) as sent,
            django_capture_on_commit_callbacks(execute=True),
        ):
            badges.check(person)

        assert [s["backfill"] for s in sent] == [False]

    def test_a_badge_with_one_tier_is_awarded_on_reaching_it(
        self, define_measured, numbers, person
    ) -> None:
        define_measured()
        numbers[person.pk] = 0
        assert badges.check(person).awarded == []
        numbers[person.pk] = 1

        assert len(badges.check(person).awarded) == 1

    def test_a_badge_that_is_not_revocable_keeps_its_tiers_when_the_number_falls(
        self, define_measured, numbers, person
    ) -> None:
        row = define_measured(tiers=[1, 10])
        numbers[person.pk] = 12
        badges.check(person)
        numbers[person.pk] = 0

        result = badges.check(person)

        assert result.revoked == 0
        assert Award.objects.filter(user=person, badge=row).count() == 2
        assert Progress.objects.get(user=person, badge=row).value == 0

    def test_a_revocable_badge_takes_back_the_tier_no_longer_reached(
        self, define_measured, numbers, person, django_capture_on_commit_callbacks
    ) -> None:
        row = define_measured(tiers=[1, 10], revocable=True)
        numbers[person.pk] = 12
        badges.check(person)
        numbers[person.pk] = 5

        with heard(badge_revoked) as sent:
            result = badges.check(person)

        assert result.revoked == 1
        assert [s["award"].tier for s in sent] == [2]
        assert list(
            Award.objects.filter(user=person).values_list("tier", flat=True)
        ) == [1]
        assert Badge.objects.get(pk=row.pk).award_count == 1

    def test_a_revocable_badge_the_person_no_longer_reaches_at_all_loses_the_count(
        self, define_measured, numbers, person
    ) -> None:
        row = define_measured(revocable=True)
        numbers[person.pk] = 1
        badges.check(person)
        numbers[person.pk] = 0

        badges.check(person)

        assert Badge.objects.get(pk=row.pk).award_count == 0

    def test_an_award_made_by_hand_is_kept_though_the_number_does_not_reach_it(
        self, define_measured, person
    ) -> None:
        row = define_measured(tiers=[1, 10], revocable=True)
        staff = UserFactory()
        Award.objects.grant(person, row, tier=2, by=staff)

        result = badges.check(person)

        assert result.revoked == 0
        assert Award.objects.get(user=person, badge=row).by_hand is True

    def test_a_tier_held_by_hand_is_not_awarded_again_when_the_number_reaches_it(
        self, define_measured, numbers, person
    ) -> None:
        row = define_measured()
        Award.objects.grant(person, row, by=UserFactory())
        numbers[person.pk] = 5

        result = badges.check(person)

        assert result.awarded == []
        assert Award.objects.get(user=person, badge=row).by_hand is True

    def test_a_badge_turned_off_is_neither_awarded_nor_taken_back(
        self, define_measured, numbers, person
    ) -> None:
        row = define_measured(revocable=True)
        numbers[person.pk] = 1
        badges.check(person)
        Badge.objects.filter(pk=row.pk).update(enabled=False)
        numbers[person.pk] = 0

        result = badges.check(person)

        assert (result.awarded, result.revoked) == ([], 0)
        assert Award.objects.filter(user=person, badge=row).count() == 1
        assert Progress.objects.get(user=person, badge=row).value == 1

    def test_a_badge_with_no_row_yet_is_skipped_and_none_is_made(
        self, badge_registry, db, person
    ) -> None:
        badge_registry.register(
            type(
                "Defined",
                (badges.BadgeDefinition,),
                {"slug": "new", "measure": lambda self, user: 5},
            )
        )

        result = badges.check(person)

        assert result.awarded == []
        assert Badge.objects.count() == 0

    @pytest.mark.parametrize("who", ["unsaved", "anonymous"])
    def test_a_person_with_no_key_is_skipped_and_nothing_is_stored(
        self, define_measured, who
    ) -> None:
        define_measured()
        user = UserFactory.build() if who == "unsaved" else AnonymousUser()

        result = badges.check(user)

        assert (result.awarded, result.revoked) == ([], 0)
        assert Award.objects.count() == 0
        assert Progress.objects.count() == 0

    def test_a_negative_number_counts_as_zero(
        self, define_measured, numbers, person
    ) -> None:
        row = define_measured()
        numbers[person.pk] = 3
        badges.check(person)
        numbers[person.pk] = -4

        result = badges.check(person)

        assert result.awarded == []
        assert Progress.objects.get(user=person, badge=row).value == 0

    def test_only_the_badges_named_are_checked(
        self, define_measured, numbers, person
    ) -> None:
        define_measured("one")
        define_measured("other")
        numbers[person.pk] = 1

        result = badges.check(person, slugs=["other"])

        assert [a.badge.slug for a in result.awarded] == ["other"]

    def test_progress_is_written_only_when_the_number_changed(
        self, define_measured, numbers, person
    ) -> None:
        row = define_measured(tiers=[10])
        numbers[person.pk] = 3
        badges.check(person)
        Progress.objects.filter(user=person, badge=row).update(value=3)
        stamp = Progress.objects.get(user=person, badge=row).updated

        badges.check(person)

        assert Progress.objects.get(user=person, badge=row).updated == stamp

    def test_a_chunk_of_people_is_read_in_as_many_queries_as_one_person(
        self, define_measured, numbers, person
    ) -> None:
        define_measured(tiers=[1, 10])
        several = [UserFactory() for _ in range(3)]
        for user in [person, *several]:
            numbers[user.pk] = 12
        BadgeChecker().check_many([person, *several])
        counts = []
        for chunk in ([person], several):
            with CaptureQueriesContext(connection) as queries:
                BadgeChecker().check_many(chunk)
            counts.append(len(queries))

        assert counts[0] == counts[1]

    def test_a_person_keyed_by_a_uuid_is_awarded_like_any_other(self) -> None:
        found = run(
            UUID_PROJECT
            % """
first = badges.check(person)
again = badges.check(person)
print(json.dumps({
    "awarded": sorted(a.tier for a in first.awarded),
    "again": len(again.awarded),
}))
"""
        )

        assert found == {"awarded": [1, 2], "again": 0}
