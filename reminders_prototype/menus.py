"""The Account Center entry for reminders."""

from flex_menu import MenuItem

from mvp_community.integrations.menus import _community_group

_community_group().append(
    MenuItem(
        name="reminders",
        view_name="reminders:list",
        extra_context={"label": "Reminders", "icon": "reminders"},
    )
)
