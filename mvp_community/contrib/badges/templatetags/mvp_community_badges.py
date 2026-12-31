"""Template tags for badges."""

from django import template
from django.contrib.auth.models import AnonymousUser

from ..people import PersonBadges

register = template.Library()


@register.simple_tag(takes_context=True)
def person_badges(context, user):
    """Return one person's badges, ready for whoever is looking at the page.

    The viewer is the signed-in person of the request, or a signed-out visitor
    when the page has none.

    Args:
        context: The template context.
        user: The person whose badges are wanted.

    Returns:
        A ``PersonBadges`` for the person, with the viewer set.
    """
    request = context.get("request")
    viewer = getattr(request, "user", None) or AnonymousUser()
    return PersonBadges(user, viewer=viewer)
