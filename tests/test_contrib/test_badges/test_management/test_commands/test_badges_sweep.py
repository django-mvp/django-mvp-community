"""The sweep that checks everyone against every badge."""

import re
from contextlib import contextmanager
from io import StringIO

import pytest
from django.core.management import call_command
from django.db import connection
from django.test.utils import CaptureQueriesContext

from demo.models import Comment
from mvp_community.contrib import badges
from mvp_community.contrib.badges.checker import BadgeChecker
from mvp_community.contrib.badges.models import Award, Badge, Progress
from mvp_community.contrib.badges.signals import badge_awarded, badge_revoked
from tests.factories import CommentFactory, UserFactory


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


def commented(self, user):
    """Count the person's comments."""
    return Comment.objects.filter(author=user).count()


def state():
    """Everything the sweep may change, to compare before and after a run."""
    return (
        sorted(Award.objects.values_list("user", "badge", "tier", "object_id")),
        sorted(Progress.objects.values_list("user", "badge", "value")),
        sorted(Badge.objects.values_list("slug", "award_count")),
    )


def sweep(**options) -> str:
    """Run the command and return what it printed."""
    out = StringIO()
    call_command("badges_sweep", stdout=out, **options)
    return out.getvalue()


class TestBadgesSweep:
    @pytest.fixture
    def talkers(self, define_badge):
        # They commented before the badge was defined, so nothing has checked them.
        people = UserFactory.create_batch(3, password=None)
        for number, person in enumerate(people):
            CommentFactory.create_batch(number, author=person)
        define_badge("talker", tiers=[1, 2], measure=commented)
        return people

    def test_it_awards_what_people_reached_before_the_badge_was_defined(
        self, talkers, django_capture_on_commit_callbacks
    ) -> None:
        with (
            heard(badge_awarded) as sent,
            django_capture_on_commit_callbacks(execute=True),
        ):
            sweep()

        held = sorted(Award.objects.values_list("user_id", "tier"))
        assert held == sorted(
            [(talkers[1].pk, 1), (talkers[2].pk, 1), (talkers[2].pk, 2)]
        )
        assert [s["backfill"] for s in sent] == [True] * 3

    def test_it_recounts_the_people_holding_each_badge(self, talkers) -> None:
        sweep()

        assert Badge.objects.get(slug="talker").award_count == 2

    def test_it_repairs_a_count_that_was_wrong(self, talkers) -> None:
        sweep()
        Badge.objects.filter(slug="talker").update(award_count=99)

        sweep()

        assert Badge.objects.get(slug="talker").award_count == 2

    def test_it_reports_how_many_it_added_and_took_back(self, talkers) -> None:
        printed = sweep()

        assert re.findall(r"\d+", printed) == ["3", "0"]

    def test_a_second_run_changes_nothing(self, talkers) -> None:
        sweep()
        before = state()

        printed = sweep()

        assert state() == before
        assert re.findall(r"\d+", printed) == ["0", "0"]

    def test_it_takes_back_what_a_revocable_badge_no_longer_measures(
        self, define_badge, person, django_capture_on_commit_callbacks
    ) -> None:
        row = define_badge("talker", tiers=[1], measure=commented, revocable=True)
        Award.objects.grant(person, row)

        with heard(badge_revoked) as sent:
            printed = sweep()

        assert Award.objects.filter(user=person).count() == 0
        assert len(sent) == 1
        assert re.findall(r"\d+", printed) == ["0", "1"]
        assert Badge.objects.get(slug="talker").award_count == 0

    def test_it_never_takes_back_an_award_made_by_hand(
        self, define_badge, person, django_user_model
    ) -> None:
        row = define_badge("talker", tiers=[1], measure=commented, revocable=True)
        staff = django_user_model.objects.create_user("staff", is_staff=True)
        badges.award(person, row, by=staff)

        sweep()

        assert Award.objects.filter(user=person).count() == 1

    def test_it_leaves_a_disabled_badge_alone(
        self, define_badge, person, django_user_model
    ) -> None:
        kept = define_badge("kept", tiers=[1], measure=commented, revocable=True)
        define_badge("earned", tiers=[1], measure=lambda self, user: 5)
        Award.objects.grant(person, kept)
        Badge.objects.update(enabled=False)

        sweep()

        assert list(Award.objects.values_list("badge__slug", flat=True)) == ["kept"]

    def test_it_makes_the_row_of_a_badge_that_has_none(
        self, define_badge, person
    ) -> None:
        define_badge("fresh", tiers=[1], measure=lambda self, user: 1)
        Badge.objects.all().delete()

        sweep()

        assert Award.objects.filter(user=person, badge__slug="fresh").count() == 1

    def test_it_walks_people_in_chunks(self, define_badge) -> None:
        define_badge("steady", tiers=[1], measure=lambda self, user: 0)
        UserFactory.create_batch(5, password=None)
        sizes = []

        BadgeChecker().sweep(
            chunk_size=2, on_chunk=lambda size, done: sizes.append(size)
        )

        assert sizes == [2, 2, 1]

    def test_it_reports_each_chunk_when_asked_for_more_detail(
        self, define_badge
    ) -> None:
        define_badge("steady", tiers=[1], measure=lambda self, user: 0)
        UserFactory()

        assert len(sweep(verbosity=2).splitlines()) > len(
            sweep(verbosity=1).splitlines()
        )

    def test_each_chunk_is_reported_with_what_it_added_and_took_back(
        self, define_badge, person
    ) -> None:
        row = define_badge("talker", tiers=[1], measure=commented, revocable=True)
        Award.objects.grant(person, row)
        CommentFactory.create_batch(2, author=UserFactory(password=None))
        reported = []

        BadgeChecker().sweep(
            on_chunk=lambda size, done: reported.append(
                (len(done.awarded), done.revoked)
            )
        )

        assert reported == [(1, 1)]

    def test_a_sweep_on_counts_that_are_right_writes_no_count(self, talkers) -> None:
        sweep()

        with CaptureQueriesContext(connection) as second:
            sweep()

        table = Badge._meta.db_table
        writes = [
            q["sql"]
            for q in second.captured_queries
            if q["sql"].startswith("UPDATE") and table in q["sql"]
        ]
        assert writes == []

    def test_the_queries_for_a_chunk_do_not_grow_with_the_people_in_it(
        self, define_badge
    ) -> None:
        # A badge whose measure asks the database nothing, so only the sweep's
        # own reads are counted.
        define_badge("steady", tiers=[1], measure=lambda self, user: 0)
        UserFactory.create_batch(3, password=None)
        sweep()

        with CaptureQueriesContext(connection) as few:
            sweep()
        UserFactory.create_batch(27, password=None)
        with CaptureQueriesContext(connection) as many:
            sweep()

        assert len(many) == len(few)
