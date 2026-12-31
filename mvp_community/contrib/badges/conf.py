"""The badges app's one setting, with its defaults."""

from django.conf import settings

DEFAULTS = {
    "featured_limit": 3,
    "list_url": "badges",
}


def setting(name: str):
    """Read one key of ``MVP_COMMUNITY_BADGES`` over its default.

    Args:
        name: A key of ``DEFAULTS``.

    Returns:
        The project's value, or the default when the project sets none.
    """
    return {**DEFAULTS, **getattr(settings, "MVP_COMMUNITY_BADGES", {})}[name]
