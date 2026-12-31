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

