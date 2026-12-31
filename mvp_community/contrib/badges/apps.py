"""App configuration for badges."""

from django.apps import AppConfig
from django.apps import apps as global_apps
from django.db import router
from django.db.models.signals import post_migrate
from django.utils.module_loading import autodiscover_modules
from django.utils.translation import gettext_lazy as _


class BadgesConfig(AppConfig):
    """Badges people earn, defined in code or created by staff."""

    name = "mvp_community.contrib.badges"
    label = "mvp_community_badges"
    verbose_name = _("Badges")
    default_auto_field = "django.db.models.BigAutoField"

    def ready(self):
        """Register each app's badges, and store a row for each after a migration."""
        autodiscover_modules("badges")
        post_migrate.connect(self.sync_rows, sender=self)

    def sync_rows(self, using="default", apps=global_apps, **kwargs):
        """Store the rows of the badges defined in code, once the tables exist.

        It does nothing when the migration state it is given has no badge model,
        or the router keeps the model off this database: the app's tables may be
        about to be removed, as by ``migrate mvp_community_badges zero``.

        Args:
            using: The database that was migrated.
            apps: The migration state's apps.
            **kwargs: Whatever else ``post_migrate`` sends.
        """
        from .checker import BadgeChecker
        from .models import Badge

        try:
            apps.get_model(self.label, "Badge")
        except LookupError:
            return
        if not router.allow_migrate_model(using, Badge):
            return
        BadgeChecker().sync()
