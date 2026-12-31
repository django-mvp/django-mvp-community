"""Staff create badges, award them by hand and take awards back, in the admin."""

import pytest
from django.urls import reverse

from mvp_community.contrib.badges.admin import BadgeAdmin
from mvp_community.contrib.badges.models import Award, Badge, Progress
from tests.factories import AwardFactory, BadgeFactory, UserFactory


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

    def test_the_slug_is_filled_from_the_name_of_a_new_badge_only(
        self, client, staff
    ) -> None:
        saved = BadgeFactory()

        added = client.get(url("badge_add")).context["adminform"]
        changed = client.get(url("badge_change", saved.pk)).context["adminform"]

        assert added.prepopulated_fields[0]["dependencies"]
        assert changed.prepopulated_fields == []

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
