"""The Account Center entry for the Badges page."""

from django.utils.translation import gettext_lazy as _
from flex_menu import MenuItem

from mvp_community.integrations.menus import _community_group

_community_group().append(
    MenuItem(
        name="badges",
        view_name="mvp_community_badges:mine",
        extra_context={"label": _("Badges"), "icon": "badges"},
    )
)
