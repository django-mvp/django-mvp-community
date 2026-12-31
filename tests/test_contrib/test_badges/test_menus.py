"""The Account Center entry and card of the Badges page."""

import re
import subprocess
import sys
import types

from django.test import override_settings
from django.urls import reverse

from mvp_community.contrib.badges import urls as badges_urls
from tests import urls as project_urls

ACCOUNT_CENTER_URL = reverse("account-center")
BADGES_URL = reverse("mvp_community_badges:mine")
CARDS_ID = 'id="account-center-cards"'

# A fresh interpreter, so what the suite imported cannot stand in for a project
# that has or lacks the app.
LIST_MENU_ENTRIES = """
import sys

import django
from django.conf import settings

apps = ["django.contrib.auth", "django.contrib.contenttypes", "django.contrib.sites"]
apps += ["mvp_community", "mvp", "flex_menu"] + sys.argv[1:]
settings.configure(INSTALLED_APPS=apps, SITE_ID=1)
django.setup()

from mvp.menus import AccountCenterMenu

community = AccountCenterMenu.get("community", maxlevel=1)
print([item.name for item in AccountCenterMenu.descendants])
print([item.name for item in community.children] if community else [])
"""


def menu_entries_with(*extra_apps: str) -> tuple[list[str], list[str]]:
    result = subprocess.run(  # noqa: S603 - fixed script, this interpreter
        [sys.executable, "-c", LIST_MENU_ENTRIES, *extra_apps],
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0, result.stderr
    everything, community = result.stdout.strip().splitlines()
    return eval(everything), eval(community)  # noqa: S307 - lists of names we printed


def links_in(markup: str) -> list[str]:
    return re.findall(r'<a[^>]*href="([^"]*)"', markup)


class TestAccountCenterEntry:
    def test_the_sidebar_links_to_the_badges_page(self, client, signed_in) -> None:
        page = client.get(ACCOUNT_CENTER_URL).content.decode()

        sidebar = page.split(CARDS_ID, 1)[0]
        assert BADGES_URL in links_in(sidebar)

    def test_the_app_adds_the_entry_to_the_community_group(self) -> None:
        everything, community = menu_entries_with("mvp_community.contrib.badges")

        assert "badges" in everything
        assert "badges" in community

    def test_without_the_app_there_is_no_entry(self) -> None:
        everything, _ = menu_entries_with()

        assert "badges" not in everything


class TestBadgesCard:
    def test_the_account_center_has_a_card_linking_to_the_page(
        self, client, signed_in
    ) -> None:
        page = client.get(ACCOUNT_CENTER_URL).content.decode()

        cards = page.split(CARDS_ID, 1)[1]
        assert BADGES_URL in links_in(cards)

    def test_a_project_without_the_badges_urls_gets_no_card(
        self, client, signed_in
    ) -> None:
        urls = types.ModuleType("urls_without_badges")
        urls.urlpatterns = [
            route
            for route in project_urls.urlpatterns
            if getattr(route, "urlconf_name", None) is not badges_urls
        ]

        with override_settings(ROOT_URLCONF=urls):
            page = client.get(ACCOUNT_CENTER_URL).content.decode()

        assert "badges" not in page.split(CARDS_ID, 1)[1]
