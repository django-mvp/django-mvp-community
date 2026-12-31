"""App configuration for badges."""

from collections import defaultdict

from django.apps import AppConfig
from django.apps import apps as global_apps
from django.contrib.auth import get_user_model
from django.db import router, transaction
from django.db.models.signals import post_delete, post_migrate, post_save
from django.utils.module_loading import autodiscover_modules
from django.utils.translation import gettext_lazy as _


class BadgesConfig(AppConfig):
    """Badges people earn, defined in code or created by staff."""

    name = "mvp_community.contrib.badges"
    label = "mvp_community_badges"
    verbose_name = _("Badges")
    default_auto_field = "django.db.models.BigAutoField"

    def ready(self):
        """Register each app's badges, watch the models they name, and store rows."""
        autodiscover_modules("badges")
        from . import menus  # noqa: F401

        if global_apps.is_installed("generic_notifications"):
            from mvp_community.integrations.notifications import (
                badges as notifications,  # noqa: F401
            )

        if global_apps.is_installed("actstream"):
            from mvp_community.integrations.activity import (
                badges as activity,  # noqa: F401
            )

        post_migrate.connect(self.sync_rows, sender=self)
        # No sender: a model is watched when a definition names it, which a test
        # that swaps the registry changes without connecting anything.
        post_save.connect(self.model_saved, dispatch_uid="badges_model_saved")
        post_delete.connect(self.model_deleted, dispatch_uid="badges_model_deleted")

    def watching(self, model) -> list:
        """Return the badges that are checked again when this model changes.

        Args:
            model: A model class.

        Returns:
            The definitions that watch it.
        """
        from .registry import registry

        return [d for d in registry.definitions.values() if model in d.watches]

    def model_saved(self, sender, instance, raw=False, **kwargs):
        """Check the people a saved object is about, once the change commits.

        Args:
            sender: The model saved.
            instance: The object saved.
            raw: True when a fixture is loading, which checks nobody.
            **kwargs: Whatever else ``post_save`` sends.
        """
        if not raw:
            self.check_after_commit(sender, instance)

    def model_deleted(self, sender, instance, **kwargs):
        """Check the people a deleted object was about, once the change commits.

        Args:
            sender: The model deleted.
            instance: The object deleted.
            **kwargs: Whatever else ``post_delete`` sends.
        """
        self.check_after_commit(sender, instance)

    def check_after_commit(self, model, instance):
        """Schedule a check of each person the object is about.

        Each person is checked against the badges that watch the model and lead
        to them, and no others. A change that is rolled back never checks.

        Args:
            model: The object's model.
            instance: The object saved or deleted.
        """
        definitions = self.watching(model)
        if not definitions:
            return
        people = {}
        wanted = defaultdict(list)
        for definition in definitions:
            for person in definition.users_for(instance):
                people[person.pk] = person
                wanted[person.pk].append(definition)
        if wanted:
            transaction.on_commit(lambda: self.check_people(people, wanted))

    def check_people(self, people, wanted):
        """Check each person against their badges, skipping anyone since deleted.

        Args:
            people: The people, by key.
            wanted: The badges to check for each person, by key.
        """
        from .checker import BadgeChecker

        checker = BadgeChecker()
        model = get_user_model()
        alive = set(
            model._default_manager.filter(pk__in=people).values_list("pk", flat=True)
        )
        for pk, person in people.items():
            if pk in alive:
                checker.check(person, wanted[pk])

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
