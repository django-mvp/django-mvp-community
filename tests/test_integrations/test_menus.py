"""The heading the package's Account Center entries sit under."""

import subprocess
import sys

# A fresh interpreter, so what the suite imported cannot stand in for a project
# that has or lacks the extras.
LIST_GROUPS = """
import sys

import django
from django.conf import settings

apps = ["django.contrib.auth", "django.contrib.contenttypes", "django.contrib.sites"]
apps += ["mvp_community", "mvp", "flex_menu"] + sys.argv[1:]
settings.configure(INSTALLED_APPS=apps, SITE_ID=1)
django.setup()

from mvp.menus import AccountCenterMenu

groups = AccountCenterMenu.children
print({group.name: [item.name for item in group.children] for group in groups})
"""


def account_center_with(*extra_apps: str) -> dict[str, list[str]]:
    result = subprocess.run(  # noqa: S603 - fixed script, this interpreter
        [sys.executable, "-c", LIST_GROUPS, *extra_apps],
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0, result.stderr
    return eval(result.stdout.strip())  # noqa: S307 - a dict of names we printed


class TestCommunityGroup:
    def test_both_extras_put_their_entries_under_one_heading(self) -> None:
        menu = account_center_with("generic_notifications", "actstream")

        assert menu["community"] == ["notification_preferences", "following"]

    def test_no_entry_of_the_package_sits_outside_the_heading(self) -> None:
        menu = account_center_with("generic_notifications", "actstream")

        assert "notification_preferences" not in menu
        assert "following" not in menu

    def test_one_extra_alone_still_gets_the_heading(self) -> None:
        menu = account_center_with("actstream")

        assert menu["community"] == ["following"]

    def test_without_the_extras_there_is_no_heading(self) -> None:
        menu = account_center_with()

        assert "community" not in menu
