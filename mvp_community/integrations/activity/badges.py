"""Earning a badge as activity, for a project with badges and activity installed."""

from actstream import action
from actstream.registry import registry
from django.utils.translation import gettext_lazy as _

from mvp_community.contrib.badges.signals import badge_awarded


def record(sender, award, backfill=False, **kwargs):
    """Record a badge earned just now as public activity.

    A secret badge is left out, so its name reaches nobody who has not earned
    it, and so is one the sweep found, which was earned long ago.
    """
    if backfill or award.badge.secret:
        return
    tier = award.tier_info
    action.send(
        award.user,
        verb=str(_("earned")),
        action_object=award.badge,
        description="" if not tier or tier.only else str(tier),
    )


def connect():
    """Let badges appear in activity, and record each one earned."""
    from mvp_community.contrib.badges.models import Badge

    registry.register(Badge)
    badge_awarded.connect(record, dispatch_uid="mvp_community_badges_activity")
