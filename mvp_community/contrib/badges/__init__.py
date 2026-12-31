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

from .definitions import BadgeDefinition, Tier
from .registry import register, registry

__all__ = ["BadgeDefinition", "Tier", "register", "registry"]
