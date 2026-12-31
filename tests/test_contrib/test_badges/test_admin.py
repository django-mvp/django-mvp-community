"""Staff create badges, award them by hand and take awards back, in the admin."""

from contextlib import contextmanager

import pytest
from django.contrib import admin
from django.contrib.admin.models import LogEntry
from django.db import connection
from django.test import RequestFactory
from django.test.utils import CaptureQueriesContext
from django.urls import reverse

from mvp_community.contrib import badges
from mvp_community.contrib.badges.admin import BadgeAdmin, ProgressAdmin
from mvp_community.contrib.badges.models import Award, AwardQuerySet, Badge, Progress
from mvp_community.contrib.badges.signals import badge_awarded, badge_revoked
from tests.factories import AwardFactory, BadgeFactory, GroupFactory, UserFactory


@contextmanager
def heard(signal):
    sent = []

    def receiver(sender, **kwargs):
        sent.append(kwargs)

    signal.connect(receiver, weak=False)
    try:
        yield sent
    finally:
        signal.disconnect(receiver)


@pytest.fixture
def staff(client, db):
    # A superuser: the permissions are not what these tests are about.
    member = UserFactory(is_staff=True, is_superuser=True)
    client.force_login(member)
    return member


def url(name, *args):
    return reverse(f"admin:mvp_community_badges_{name}", args=args)


class TestBadgeAdmin:
    def test_staff_add_a_badge_that_is_stored_as_made_in_the_admin(
        self, client, staff
    ) -> None:
        response = client.post(
            url("badge_add"),
            {
                "name": "Founding member",
                "slug": "founding-member",
                "description": "Here at the start.",
                "icon": "star",
                "secret": "on",
                "enabled": "on",
                "award_count": "99",
            },
        )

        assert response.status_code == 302
        badge = Badge.objects.get(slug="founding-member")
        assert badge.origin == Badge.Origin.ADMIN
        assert (badge.name, badge.description, badge.icon) == (
            "Founding member",
            "Here at the start.",
            "star",
        )
        assert badge.secret
        assert badge.enabled
        assert badge.award_count == 0

    def test_an_icon_the_site_has_not_registered_is_refused_and_nothing_is_stored(
        self, client, staff
    ) -> None:
        response = client.post(
            url("badge_add"),
            {"name": "Odd", "slug": "odd", "icon": "no-such-icon", "enabled": "on"},
        )

        assert response.status_code == 200
        errors = response.context["adminform"].form.errors.as_data()
        assert [error.code for error in errors["icon"]] == ["unknown_icon"]
        assert not Badge.objects.filter(slug="odd").exists()

    def test_the_same_icon_is_refused_when_a_badge_is_changed(
        self, client, staff
    ) -> None:
        saved = BadgeFactory(icon="star")

        response = client.post(
            url("badge_change", saved.pk),
            {"name": "Odd", "slug": saved.slug, "icon": "no-such-icon"},
        )

        assert response.status_code == 200
        saved.refresh_from_db()
        assert saved.icon == "star"

    def test_a_badge_with_no_icon_is_accepted_and_draws_the_default(
        self, client, staff
    ) -> None:
        response = client.post(
            url("badge_add"),
            {"name": "Plain", "slug": "plain", "icon": "", "enabled": "on"},
        )

        assert response.status_code == 302
        assert Badge.objects.get(slug="plain").display_icon == "badges"

    def test_the_slug_is_filled_from_the_name_of_a_new_badge_only(
        self, client, staff
    ) -> None:
        saved = BadgeFactory()

        added = client.get(url("badge_add")).context["adminform"]
        changed = client.get(url("badge_change", saved.pk)).context["adminform"]

        assert added.prepopulated_fields[0]["dependencies"]
        assert changed.prepopulated_fields == []

    def test_a_badge_links_to_awarding_it(self, client, staff) -> None:
        saved = BadgeFactory()

        response = client.get(url("badge_change", saved.pk))

        link = url("award_add") + f"?badge={saved.pk}"
        assert link in response.content.decode()

    def test_a_code_badge_is_locked_except_for_being_switched(
        self, client, staff, define_badge
    ) -> None:
        coded = define_badge("coded", name="From code", tiers=[3, 70], secret=True)

        page = client.get(url("badge_change", coded.pk))
        response = client.post(
            url("badge_change", coded.pk),
            {"name": "Hacked", "slug": "hacked", "secret": "", "enabled": ""},
        )

        assert set(page.context["adminform"].form.fields) == {"enabled"}
        assert response.status_code == 302
        coded.refresh_from_db()
        assert (coded.name, coded.slug, coded.secret) == ("From code", "coded", True)
        assert not coded.enabled

    def test_a_code_badge_shows_its_tiers_with_their_thresholds(
        self, define_badge
    ) -> None:
        coded = define_badge("coded", tiers=[3, 70])

        line = BadgeAdmin.tier_list(None, coded)

        assert "3" in line
        assert "70" in line

    def test_a_badge_is_switched_in_the_list(self, client, staff) -> None:
        saved = BadgeFactory(enabled=True)

        response = client.post(
            url("badge_changelist"),
            {
                "form-TOTAL_FORMS": "1",
                "form-INITIAL_FORMS": "1",
                "form-MIN_NUM_FORMS": "0",
                "form-MAX_NUM_FORMS": "1000",
                "form-0-id": str(saved.pk),
                "form-0-enabled": "",
                "_save": "Save",
            },
        )

        assert response.status_code == 302
        saved.refresh_from_db()
        assert not saved.enabled

    def test_a_code_badge_cannot_be_deleted_while_the_code_defines_it(
        self, client, staff, define_badge
    ) -> None:
        coded = define_badge("coded")

        page = client.get(url("badge_delete", coded.pk))
        response = client.post(url("badge_delete", coded.pk), {"post": "yes"})

        assert page.status_code == 403
        assert response.status_code == 403
        assert Badge.objects.filter(pk=coded.pk).exists()

    def test_deleting_selected_badges_refuses_when_one_is_defined_in_code(
        self, client, staff, define_badge
    ) -> None:
        coded = define_badge("coded")
        made = BadgeFactory()

        response = client.post(
            url("badge_changelist"),
            {
                "action": "delete_selected",
                "_selected_action": [coded.pk, made.pk],
                "post": "yes",
            },
        )

        assert response.status_code == 403
        assert Badge.objects.filter(pk__in=[coded.pk, made.pk]).count() == 2

    def test_a_badge_made_in_the_admin_can_be_deleted_with_its_awards(
        self, client, staff
    ) -> None:
        made = BadgeFactory()
        AwardFactory(badge=made)

        response = client.post(url("badge_delete", made.pk), {"post": "yes"})

        assert response.status_code == 302
        assert not Badge.objects.filter(pk=made.pk).exists()
        assert not Award.objects.exists()

    def test_a_badge_the_code_no_longer_defines_can_be_switched_off_and_deleted(
        self, client, staff, define_badge, badge_registry
    ) -> None:
        gone = define_badge("gone")
        AwardFactory(badge=gone)
        Progress.objects.create(user=UserFactory(), badge=gone, value=2)
        badge_registry.definitions.clear()

        switched = client.post(url("badge_change", gone.pk), {"enabled": ""})
        deleted = client.post(url("badge_delete", gone.pk), {"post": "yes"})

        assert switched.status_code == 302
        assert deleted.status_code == 302
        assert not Badge.objects.filter(pk=gone.pk).exists()
        assert not Award.objects.exists()
        assert not Progress.objects.exists()


def choice_values(form):
    values = []
    for value, label in form.fields["choice"].choices:
        # A badge with several tiers is a group: its name, then its options.
        if isinstance(label, list):
            values.extend(option for option, _ in label)
        else:
            values.append(value)
    return values


def add_award(client, person, badge, tier=1):
    return client.post(
        url("award_add"), {"user": person.pk, "choice": f"{badge.pk}:{tier}"}
    )


class TestAwardAdmin:
    def test_the_list_asks_as_many_questions_for_three_awards_as_for_thirty(
        self, client, staff, person, define_badge
    ) -> None:
        each = define_badge("each", per_object=True)

        def queries_with(total: int) -> int:
            while Award.objects.count() < total:
                Award.objects.grant(person, each, obj=GroupFactory())
            with CaptureQueriesContext(connection) as queries:
                assert client.get(url("award_changelist")).status_code == 200
            return len(queries)

        # The first page drawn fills Django's content type cache.
        queries_with(3)

        assert queries_with(3) == queries_with(30)

    def test_staff_award_a_badge_made_in_the_admin(
        self, client, staff, person, django_capture_on_commit_callbacks
    ) -> None:
        made = BadgeFactory()

        with (
            heard(badge_awarded) as sent,
            django_capture_on_commit_callbacks(execute=True),
        ):
            response = add_award(client, person, made)

        assert response.status_code == 302
        award = Award.objects.get()
        assert (award.user, award.badge, award.tier) == (person, made, 1)
        assert award.awarded_by == staff
        assert award.by_hand
        made.refresh_from_db()
        assert made.award_count == 1
        assert [(s["award"], s["backfill"]) for s in sent] == [(award, False)]

    def test_staff_award_the_chosen_tier_of_a_code_badge(
        self, client, staff, person, define_badge
    ) -> None:
        coded = define_badge("coded", tiers=[1, 5, 25])

        response = add_award(client, person, coded, tier=2)

        assert response.status_code == 302
        award = Award.objects.get()
        assert (award.badge, award.tier, award.by_hand) == (coded, 2, True)

    def test_a_badge_with_no_object_is_awarded_with_none_when_earned_per_object(
        self, client, staff, person, define_badge
    ) -> None:
        per_object = define_badge("posts", per_object=True)

        add_award(client, person, per_object)

        award = Award.objects.get()
        assert (award.content_type, award.object_id) == (None, None)

    def test_the_choices_are_each_enabled_badge_and_its_tiers_and_no_other(
        self, client, staff, define_badge
    ) -> None:
        several = define_badge("several", tiers=[1, 5, 25])
        single = define_badge("single")
        per_object = define_badge("posts", per_object=True)
        made = BadgeFactory()
        off = BadgeFactory(enabled=False)
        Badge.objects.filter(pk=single.pk).update(enabled=True)

        form = client.get(url("award_add")).context["adminform"].form

        values = choice_values(form)
        assert [v for v in values if v.startswith(f"{several.pk}:")] == [
            f"{several.pk}:1",
            f"{several.pk}:2",
            f"{several.pk}:3",
        ]
        assert {f"{single.pk}:1", f"{per_object.pk}:1", f"{made.pk}:1"} <= set(values)
        assert not [v for v in values if v.startswith(f"{off.pk}:")]
        assert f"{single.pk}:2" not in values

    def test_a_badge_that_is_off_cannot_be_posted(self, client, staff, person) -> None:
        off = BadgeFactory(enabled=False)

        response = add_award(client, person, off)

        assert response.status_code == 200
        form = response.context["adminform"].form
        assert form.has_error("choice", code="invalid_choice")
        assert not Award.objects.exists()

    def test_a_tier_the_person_holds_is_refused_on_the_choice(
        self, client, staff, person
    ) -> None:
        made = BadgeFactory()
        add_award(client, person, made)

        response = add_award(client, person, made)

        assert response.status_code == 200
        assert response.context["adminform"].form.has_error(
            "choice", code="already_held"
        )
        assert Award.objects.count() == 1

    def test_a_race_for_the_same_tier_stores_nothing_and_sends_staff_back(
        self, client, staff, person, monkeypatch
    ) -> None:
        made = BadgeFactory()
        monkeypatch.setattr(AwardQuerySet, "grant", lambda self, *a, **k: None)

        response = add_award(client, person, made)

        assert response.status_code == 302
        assert response["Location"] == url("award_add")
        assert not Award.objects.exists()
        assert not LogEntry.objects.exists()

    def test_the_badge_a_link_names_is_the_one_chosen(self, client, staff) -> None:
        made = BadgeFactory()

        form = (
            client.get(url("award_add") + f"?badge={made.pk}").context["adminform"].form
        )

        assert form.initial["choice"] == f"{made.pk}:1"

    def test_an_award_opens_read_only_and_a_post_changes_nothing(
        self, client, staff
    ) -> None:
        award = AwardFactory()

        page = client.get(url("award_change", award.pk))
        client.post(url("award_change", award.pk), {"featured": "on", "hidden": "on"})

        assert page.status_code == 200
        assert not page.context["adminform"].form.fields
        award.refresh_from_db()
        assert (award.featured, award.hidden) == (False, False)

    def test_taking_back_one_award_sends_it_and_recounts(
        self, client, staff, person, django_capture_on_commit_callbacks
    ) -> None:
        made = BadgeFactory()
        with django_capture_on_commit_callbacks(execute=True):
            add_award(client, person, made)
        award = Award.objects.get()

        with heard(badge_revoked) as sent:
            response = client.post(url("award_delete", award.pk), {"post": "yes"})

        assert response.status_code == 302
        assert not Award.objects.exists()
        assert [s["award"].pk for s in sent] == [award.pk]
        made.refresh_from_db()
        assert made.award_count == 0

    def test_taking_back_selected_awards_sends_each_once_and_recounts(
        self, client, staff
    ) -> None:
        made = BadgeFactory()
        awards = [Award.objects.grant(UserFactory(), made, by=staff) for _ in range(3)]
        keep = awards.pop()

        with heard(badge_revoked) as sent:
            confirm = client.post(
                url("award_changelist"),
                {
                    "action": "delete_selected",
                    "_selected_action": [a.pk for a in awards],
                },
            )
            client.post(
                url("award_changelist"),
                {
                    "action": "delete_selected",
                    "_selected_action": [a.pk for a in awards],
                    "post": "yes",
                },
            )

        assert confirm.status_code == 200
        assert sorted(s["award"].pk for s in sent) == sorted(a.pk for a in awards)
        assert list(Award.objects.all()) == [keep]
        made.refresh_from_db()
        assert made.award_count == 1

    def test_a_code_badge_award_the_measure_reaches_comes_back_at_the_next_check(
        self, client, staff, person, define_badge
    ) -> None:
        coded = define_badge("loud", measure=lambda self, user: 5)
        badges.check(person)
        award = Award.objects.get(badge=coded)

        client.post(url("award_delete", award.pk), {"post": "yes"})
        assert not Award.objects.exists()
        badges.check(person)

        assert Award.objects.filter(user=person, badge=coded, by_hand=False).exists()

    def test_awards_are_listed_and_filtered_by_badge(self, client, staff) -> None:
        wanted, other = AwardFactory(), AwardFactory()

        page = client.get(
            url("award_changelist"), {"badge__id__exact": wanted.badge_id}
        )

        assert page.status_code == 200
        assert list(page.context["cl"].result_list) == [wanted]
        assert other.pk

    def test_the_person_is_found_by_the_autocomplete(
        self, client, staff, person
    ) -> None:
        response = client.get(
            reverse("admin:autocomplete"),
            {
                "term": person.username,
                "app_label": "mvp_community_badges",
                "model_name": "award",
                "field_name": "user",
            },
        )

        assert response.status_code == 200
        assert str(person.pk) in [r["id"] for r in response.json()["results"]]


class TestProgressAdmin:
    def test_progress_is_listed_and_filtered_by_badge(self, client, staff) -> None:
        wanted = Progress.objects.create(
            user=UserFactory(), badge=BadgeFactory(), value=3
        )
        Progress.objects.create(user=UserFactory(), badge=BadgeFactory(), value=1)

        page = client.get(
            url("progress_changelist"), {"badge__id__exact": wanted.badge_id}
        )

        assert page.status_code == 200
        assert list(page.context["cl"].result_list) == [wanted]

    def test_progress_cannot_be_added_changed_or_deleted(self, client, staff) -> None:
        row = Progress.objects.create(user=UserFactory(), badge=BadgeFactory(), value=3)

        responses = [
            client.get(url("progress_add")),
            client.post(url("progress_change", row.pk), {"value": "99"}),
            client.get(url("progress_delete", row.pk)),
            client.post(url("progress_delete", row.pk), {"post": "yes"}),
        ]

        assert [r.status_code for r in responses] == [403, 403, 403, 403]
        row.refresh_from_db()
        assert row.value == 3

    def test_a_person_with_progress_can_still_be_deleted_in_the_user_admin(
        self, client, staff
    ) -> None:
        person = UserFactory()
        Progress.objects.create(user=person, badge=BadgeFactory(), value=3)

        response = client.post(
            reverse("admin:demo_user_delete", args=[person.pk]), {"post": "yes"}
        )

        assert response.status_code == 302
        assert not Progress.objects.exists()

    def test_a_request_with_no_resolved_page_is_refused_deleting_progress(
        self,
    ) -> None:
        progress_admin = ProgressAdmin(Progress, admin.site)
        request = RequestFactory().get("/")

        assert request.resolver_match is None
        assert progress_admin.has_delete_permission(request) is False
