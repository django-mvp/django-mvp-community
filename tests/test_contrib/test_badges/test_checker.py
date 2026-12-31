"""Keeping the stored badges in step with the badges defined in code."""

from django.apps import apps
from django.apps.registry import Apps
from django.db.models.signals import post_migrate

from mvp_community.contrib.badges.checker import BadgeChecker
from mvp_community.contrib.badges.models import Badge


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
