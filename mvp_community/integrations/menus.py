"""The heading the package's Account Center entries sit under."""

from django.utils.translation import gettext_lazy as _
from mvp.menus import AccountCenterMenu, MenuGroup


def _community_group() -> MenuGroup:
    """Return the package's group in the Account Center menu, adding it on first use.

    Each extra adds its entry here rather than to the menu itself. An entry
    appended straight to the menu has no heading of its own and is drawn under
    whichever group happens to come before it.

    Returns:
        The group, the same one on every call.
    """
    group = AccountCenterMenu.get("community", maxlevel=1)
    if group is None:
        group = MenuGroup(name="community", extra_context={"label": _("Community")})
        AccountCenterMenu.append(group)
    return group
