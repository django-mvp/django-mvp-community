"""What a project gets from the badges app, and what it gets without it."""

import json
import subprocess
import sys

# A fresh interpreter, so the suite's own INSTALLED_APPS cannot stand in for a
# project that has or lacks the badges app. It migrates an empty in-memory
# database and prints what the project ended up with.
PROJECT = """
import json
import sys

import django
from django.conf import settings

installed = [
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sites",
    "mvp_community",
    "mvp",
    "flex_menu",
    *sys.argv[1:],
]
settings.configure(
    INSTALLED_APPS=installed,
    SITE_ID=1,
    DATABASES={
        "default": {"ENGINE": "django.db.backends.sqlite3", "NAME": ":memory:"}
    },
)
django.setup()

from django.core.management import call_command
from django.db import connection

call_command("migrate", verbosity=0)
found = {"tables": connection.introspection.table_names()}

if "generic_notifications" in installed:
    from generic_notifications.registry import registry

    found["notification_types"] = sorted(
        getattr(kind, "key", str(kind)) for kind in registry.get_all_types()
    )

from mvp.menus import AccountCenterMenu

community = AccountCenterMenu.get("community", maxlevel=1)
found["community_items"] = (
    [item.name for item in community.children] if community else []
)
print(json.dumps(found))
"""


def project_with(*extra_apps: str) -> dict:
    """Start a fresh interpreter whose project installs these apps and migrate it.

    Args:
        *extra_apps: Apps to install after the package's own.

    Returns:
        ``tables``, ``notification_types`` (when the notifications package is
        installed) and ``community_items``.
    """
    result = subprocess.run(  # noqa: S603 - fixed script, this interpreter
        [sys.executable, "-c", PROJECT, *extra_apps],
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0, result.stderr
    return json.loads(result.stdout.strip().splitlines()[-1])


class TestWithoutTheApp:
    def test_migrating_creates_no_badge_tables(self) -> None:
        found = project_with()

        assert [
            t for t in found["tables"] if t.startswith("mvp_community_badges")
        ] == []

    def test_no_notification_type_is_added(self) -> None:
        found = project_with("generic_notifications")

        assert "badge_earned" not in found["notification_types"]

    def test_no_menu_item_is_added(self) -> None:
        found = project_with("generic_notifications")

        assert "badges" not in found["community_items"]
