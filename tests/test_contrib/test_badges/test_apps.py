"""What a project gets from the badges app, and what it gets without it."""

import json
import subprocess
import sys
from pathlib import Path

import pytest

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


# A project with one app that defines a badge. It migrates, reads the rows the
# migration stored, then migrates the badges app back to zero, which sends
# post_migrate with a state that has no badge model.
MIGRATE_THERE_AND_BACK = """
import json
import sys

import django
from django.conf import settings

sys.path.insert(0, sys.argv[1])
settings.configure(
    INSTALLED_APPS=[
        "django.contrib.auth",
        "django.contrib.contenttypes",
        "mvp_community.contrib.badges",
        "shop",
    ],
    DATABASES={
        "default": {"ENGINE": "django.db.backends.sqlite3", "NAME": ":memory:"}
    },
)
django.setup()

from django.core.management import call_command
from django.db import connection

from mvp_community.contrib.badges.models import Badge

def badge_tables():
    return [
        t for t in connection.introspection.table_names()
        if t.startswith("mvp_community_badges")
    ]

call_command("migrate", verbosity=0)
found = {
    "rows": list(Badge.objects.values_list("slug", "enabled")),
    "tables": badge_tables(),
}
call_command("migrate", "mvp_community_badges", "zero", verbosity=0)
found["tables_after_zero"] = badge_tables()
print(json.dumps(found))
"""

# A project whose user model is keyed by a UUID from the start, as a host
# project's is. The person's key cannot be swapped in after the models exist.
UUID_PROJECT = """
import json

import django
from django.conf import settings

settings.configure(
    AUTH_USER_MODEL="uuid_users.UUIDUser",
    INSTALLED_APPS=[
        "django.contrib.auth",
        "django.contrib.contenttypes",
        "tests.uuid_users",
        "mvp_community.contrib.badges",
    ],
    DATABASES={
        "default": {"ENGINE": "django.db.backends.sqlite3", "NAME": ":memory:"}
    },
)
django.setup()

from django.contrib.auth import get_user_model
from django.core.management import call_command

from mvp_community.contrib.badges.models import Award, Badge

call_command("migrate", run_syncdb=True, verbosity=0)
person = get_user_model().objects.create(email="person@example.com")
badge = Badge.objects.create(slug="uuid-badge")

award = Award.objects.grant(person, badge)
for_person = Award.objects.grant(person, badge, tier=2, obj=person)
print(
    json.dumps(
        {
            "granted": award is not None and for_person is not None,
            "again": Award.objects.grant(person, badge) is None,
            "held": Award.objects.filter(user=person).count(),
            "count": Badge.objects.get(pk=badge.pk).award_count,
            "earned_for": for_person.earned_for == person,
        }
    )
)
"""

REPOSITORY = Path(__file__).resolve().parents[3]


def run(script: str, *arguments: str) -> dict:
    """Run a script in a fresh interpreter at the repository root.

    Args:
        script: The program to run.
        *arguments: Its arguments.

    Returns:
        What it printed on its last line, read as JSON.
    """
    result = subprocess.run(  # noqa: S603 - fixed script, this interpreter
        [sys.executable, "-c", script, *arguments],
        capture_output=True,
        text=True,
        check=False,
        cwd=REPOSITORY,
    )
    assert result.returncode == 0, result.stderr
    return json.loads(result.stdout.strip().splitlines()[-1])


@pytest.fixture(scope="class")
def migrated_shop(tmp_path_factory) -> dict:
    """Migrate a project whose app defines one badge, then migrate badges to zero."""
    root = tmp_path_factory.mktemp("project")
    shop = root / "shop"
    shop.mkdir()
    (shop / "__init__.py").write_text("")
    (shop / "badges.py").write_text(
        "from mvp_community.contrib import badges\n\n\n"
        "@badges.register\n"
        "class Buyer(badges.BadgeDefinition):\n"
        '    slug = "buyer"\n'
    )
    return run(MIGRATE_THERE_AND_BACK, str(root))


class TestWithTheApp:
    def test_migrating_stores_a_row_for_each_badge_defined_in_code(
        self, migrated_shop
    ) -> None:
        assert migrated_shop["rows"] == [["buyer", True]]
        assert migrated_shop["tables"] != []

    def test_the_badges_app_migrates_back_to_zero(self, migrated_shop) -> None:
        assert migrated_shop["tables_after_zero"] == []

    def test_a_person_keyed_by_a_uuid_is_awarded_like_any_other(self) -> None:
        found = run(UUID_PROJECT)

        assert found == {
            "granted": True,
            "again": True,
            "held": 2,
            "count": 1,
            "earned_for": True,
        }
