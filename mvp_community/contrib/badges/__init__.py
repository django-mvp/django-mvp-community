"""Badges people earn, as an app a project adds to INSTALLED_APPS on its own.

Define a badge in an app's ``badges.py``::

    from mvp_community.contrib import badges


    @badges.register
    class Commenter(badges.BadgeDefinition):
        slug = "commenter"
        name = _("Commenter")
        tiers = [badges.Tier(1, _("Bronze")), badges.Tier(10, _("Silver"))]
        watches = {Comment: "author"}

        def measure(self, user):
            return Comment.objects.filter(author=user).count()

Then call ``badges.check(user)`` wherever something happens that could earn
one, or let ``watches`` do it.
"""

from .definitions import BadgeDefinition, Tier
from .registry import register, registry

__all__ = [
    "BadgeDefinition",
    "Tier",
    "award",
    "check",
    "register",
    "registry",
    "revoke",
]


def check(user, slugs=None):
    """Check a person against the badges defined in code, and award what they reached.

    Args:
        user: The person.
        slugs: Only these badges. Empty checks every one.

    Returns:
        What changed: ``awarded`` and ``revoked``.
    """
    from .checker import BadgeChecker

    definitions = [registry.get(slug) for slug in slugs] if slugs else None
    return BadgeChecker().check(user, [d for d in definitions or [] if d] or None)


def award(user, badge, by=None, obj=None, tier=1):
    """Award a badge by hand, as staff do in the admin.

    Args:
        user: The person.
        badge: The ``Badge``, or its slug.
        by: Who awarded it.
        obj: What it was awarded for, if anything.
        tier: Which tier, counting from 1.

    Returns:
        The new award, or None when the person held it already.
    """
    from .models import Award, Badge

    if isinstance(badge, str):
        badge = Badge.objects.get(slug=badge)
    return Award.objects.grant(user, badge, tier, obj=obj, by=by)


def revoke(awards):
    """Take awards back, sending ``badge_revoked`` for each.

    Args:
        awards: A queryset of ``Award``.
    """
    awards.revoke()
