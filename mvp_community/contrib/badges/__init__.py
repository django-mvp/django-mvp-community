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
    from .models import Award

__all__ = [
    "BadgeDefinition",
    "Tier",
    "award",
    "check",
    "register",
    "registry",
    "revoke",
]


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


def award(user, badge, by, obj=None, tier: int = 1) -> "Award | None":
    """Award a person one tier of a badge by hand.

    The award is marked as made by hand, so a check never takes it back. It is
    announced once the transaction commits. A badge staff turned off cannot be
    awarded.

    Args:
        user: The person.
        badge: The ``Badge``, or its slug.
        by: The staff member awarding it.
        obj: What the award is for, for a badge earned once per object.
        tier: The tier's position, counting from 1.

    Returns:
        The new award, or None when the person already held it or the badge is
        turned off.

    Raises:
        Badge.DoesNotExist: When no badge has the slug.
        ValueError: When ``by`` is None.
    """
    from .models import Award, Badge

    if by is None:
        raise ValueError("An award by hand needs the person awarding it as `by`.")
    if isinstance(badge, str):
        badge = Badge.objects.get(slug=badge)
    if not badge.enabled:
        return None
    granted: Award | None = Award.objects.grant(user, badge, tier=tier, obj=obj, by=by)
    return granted


def revoke(awards) -> int:
    """Take awards back, saying so for each and recounting the badges.

    Args:
        awards: A queryset of ``Award``.

    Returns:
        How many awards were taken back.
    """
    taken: int = awards.revoke()
    return taken
