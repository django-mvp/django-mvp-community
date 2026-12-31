"""Template tags for badges."""

from django import template

from ..people import PersonBadges

register = template.Library()


@register.simple_tag
def person_badges(user):
    """Return one person's badges: ``earned``, ``featured`` and ``in_progress``.

    Args:
        user: The person.

    Returns:
        A ``PersonBadges``.
    """
    return PersonBadges(user)


@register.filter
def tier_of(mine, badge):
    """Return a person's highest tier of a badge, or None.

    Args:
        mine: The person's ``PersonBadges``.
        badge: The badge.

    Returns:
        The tier, or None when the person has not earned it.
    """
    return mine.top_tiers.get(badge.pk) if mine else None
