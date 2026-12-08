"""The Account Center entry for notification preferences."""

from django.utils.translation import gettext_lazy as _
from flex_menu import MenuItem

from mvp_community.integrations.menus import _community_group

_community_group().append(
    MenuItem(
        name="notification_preferences",
        view_name="mvp_community_notifications:preferences",
        extra_context={"label": _("Notifications"), "icon": "notifications"},
    )
)
