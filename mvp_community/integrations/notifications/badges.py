"""The "Badge earned" notification, for a project with badges and notifications installed."""

from django.dispatch import receiver
from django.urls import NoReverseMatch, reverse
from django.utils.translation import gettext_lazy as _
from generic_notifications import send_notification
from generic_notifications.types import NotificationType, register

from mvp_community.contrib.badges.signals import badge_awarded


@register
class BadgeEarned(NotificationType):
    """The person earned a badge, or a higher tier of one."""

    key = "badge_earned"
    name = _("Badge earned")
    description = _("When you earn a badge or reach a new tier")


@receiver(badge_awarded, dispatch_uid="mvp_community_badges_notify")
def notify(sender, award, backfill=False, **kwargs):
    """Tell the person about a badge they earned just now.

    Awards the sweep finds were earned long ago, so they are not announced.
    """
    if backfill:
        return
    tier = award.tier_info
    name = award.badge.display_name
    if tier and not tier.only:
        subject = _("You earned %(badge)s · %(tier)s") % {"badge": name, "tier": tier}
    else:
        subject = _("You earned %(badge)s") % {"badge": name}
    try:
        url = reverse("mvp_community_badges:mine")
    except NoReverseMatch:
        url = ""
    send_notification(
        recipient=award.user,
        notification_type=BadgeEarned,
        subject=str(subject),
        text=str(award.badge.display_description),
        url=url,
    )
