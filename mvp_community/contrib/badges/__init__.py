"""Badges people earn, as an app a project adds to INSTALLED_APPS on its own.

Define a badge in an app's ``badges.py``::

    from mvp_community.contrib import badges


    @badges.register
    class Commenter(badges.BadgeDefinition):
        slug = "commenter"
        name = _("Commenter")
        tiers = [badges.Tier(1, _("Bronze")), badges.Tier(10, _("Silver"))]

        def measure(self, user):
            return Comment.objects.filter(author=user).count()
"""

from typing import TYPE_CHECKING

from .definitions import BadgeDefinition, Tier
from .registry import register, registry

if TYPE_CHECKING:
    from .checker import CheckResult

__all__ = ["BadgeDefinition", "Tier", "check", "register", "registry"]


def check(user, slugs: list[str] | None = None) -> "CheckResult":
    """Measure a person against the badges, awarding every tier they have reached.

    A revocable badge also takes back the tiers the person no longer reaches,
    other than awards made by hand. A badge staff turned off is left alone.

    Args:
        user: The person. Someone not saved or not signed in gets an empty result.
        slugs: The badges to check, by slug. None checks every badge.

    Returns:
        A ``CheckResult``: the new awards in ``awarded`` and the number taken
        back in ``revoked``.
    """
    # Imported here because the models cannot load until the apps are ready,
    # and a project's apps import this package while they load.
    from .checker import BadgeChecker

    definitions = None
    if slugs is not None:
        definitions = [d for d in registry.all() if d.slug in slugs]
    return BadgeChecker().check(user, definitions)
