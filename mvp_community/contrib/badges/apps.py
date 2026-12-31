"""App configuration for badges."""

from django.apps import AppConfig
from django.utils.translation import gettext_lazy as _


class BadgesConfig(AppConfig):
    """Badges people earn, defined in code or created by staff."""

    name = "mvp_community.contrib.badges"
    label = "mvp_community_badges"
    verbose_name = _("Badges")
    default_auto_field = "django.db.models.BigAutoField"
