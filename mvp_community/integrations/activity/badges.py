"""Earning a badge as activity, for a project with badges and activity installed."""

from actstream import action
from actstream.registry import registry
from django.dispatch import receiver

from mvp_community.contrib.badges.models import Badge
from mvp_community.contrib.badges.signals import badge_awarded

DISPATCH_UID = "mvp_community_badges_activity"

# Only Badge: registering a model adds a relation that deletes its entries along
# with it, so registering Award would lose the entry when an award is taken back.
registry.register(Badge)


@receiver(badge_awarded, dispatch_uid=DISPATCH_UID)
def record(sender, award, backfill=False, **kwargs):
    """Record a badge earned just now as public activity.

    A secret badge is left out, so its name reaches nobody who has not earned
    it, and so is an award the sweep found, which was earned long ago.

    Args:
        sender: The model the award belongs to.
        award: The award.
        backfill: True when the sweep found the award.
        **kwargs: Whatever else the signal sends.
    """
    if backfill or award.badge.secret:
        return
    tier = award.tier_info
    action.send(
        award.user,
        verb="earned",
        action_object=award.badge,
        description=str(tier) if tier and tier.shown else "",
    )
