"""App configuration for badges."""

from django.apps import AppConfig, apps
from django.db import transaction
from django.db.models.signals import post_delete, post_migrate, post_save
from django.utils.module_loading import autodiscover_modules
from django.utils.translation import gettext_lazy as _


def sync_badges(sender, **kwargs):
    """Give every badge defined in code its row once the tables exist."""
    from .checker import BadgeChecker

    BadgeChecker().sync()


def check_watched(sender, instance, **kwargs):
    """Check a watched object's people again once the change is committed."""
    from .checker import BadgeChecker
    from .registry import registry

    definitions = registry.watching(sender)
    people = {user.pk: user for d in definitions for user in d.users_for(instance)}

    def run():
        checker = BadgeChecker()
        for user in people.values():
            checker.check(user, definitions)

    transaction.on_commit(run)


class BadgesConfig(AppConfig):
    """Badges: defined in code or in the admin, earned, featured and hidden."""

    name = "mvp_community.contrib.badges"
    label = "mvp_community_badges"
    verbose_name = _("Badges")
    default_auto_field = "django.db.models.BigAutoField"

    def ready(self):
        """Find each app's badges, watch their models, and wire the other features."""
        from . import menus  # noqa: F401
        from .registry import registry

        autodiscover_modules("badges")
        for model in registry.watched_models():
            post_save.connect(check_watched, sender=model, weak=False)
            post_delete.connect(check_watched, sender=model, weak=False)
        post_migrate.connect(sync_badges, sender=self)

        if apps.is_installed("generic_notifications"):
            from mvp_community.integrations.notifications import (
                badges as notifications,  # noqa: F401
            )
        if apps.is_installed("actstream"):
            from mvp_community.integrations.activity import badges as activity

            activity.connect()
