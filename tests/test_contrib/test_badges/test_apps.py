"""What a project gets from the badges app, and what it gets without it."""

import json
import subprocess
import sys
from pathlib import Path

import pytest
from django.apps import apps
from django.db import transaction
from django.utils.functional import SimpleLazyObject

from demo.models import Comment, Post
from mvp_community.contrib.badges.models import Award
from tests.factories import CommentFactory, PostFactory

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

if "actstream" in installed:
    from actstream.registry import label, registry as activity_registry

    found["activity_models"] = sorted(label(model) for model in activity_registry)

found["integrations"] = sorted(
    name
    for name in sys.modules
    if name.startswith("mvp_community.integrations.") and name.endswith(".badges")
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
        installed), ``activity_models`` (when the activity package is installed),
        ``integrations`` (the badges integration modules imported) and
        ``community_items``.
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


BADGES = "mvp_community.contrib.badges"
NOTIFICATIONS_INTEGRATION = "mvp_community.integrations.notifications.badges"
ACTIVITY_INTEGRATION = "mvp_community.integrations.activity.badges"


class TestTheExtras:
    def test_with_neither_extra_no_integration_is_imported(self) -> None:
        found = project_with(BADGES)

        assert found["integrations"] == []

    def test_with_the_notifications_extra_its_integration_adds_the_type(
        self,
    ) -> None:
        found = project_with(BADGES, "generic_notifications")

        assert found["integrations"] == [NOTIFICATIONS_INTEGRATION]
        assert "badge_earned" in found["notification_types"]

    def test_with_the_activity_extra_its_integration_registers_the_badge(
        self,
    ) -> None:
        found = project_with(BADGES, "actstream")

        assert found["integrations"] == [ACTIVITY_INTEGRATION]
        assert "mvp_community_badges.badge" in found["activity_models"]
        assert "mvp_community_badges.award" not in found["activity_models"]

    def test_with_both_extras_each_integration_is_imported(self) -> None:
        found = project_with(BADGES, "generic_notifications", "actstream")

        assert found["integrations"] == [
            ACTIVITY_INTEGRATION,
            NOTIFICATIONS_INTEGRATION,
        ]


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


@pytest.fixture
def watcher(define_badge):
    """Define a badge that counts a person's comments and notes each time it measures.

    Returns:
        A function taking the badge's attributes and returning the list of keys of
        the people it measured, which grows as checks run.
    """

    def define(slug="talker", **attributes):
        measured = []

        def measure(self, user):
            measured.append(user.pk)
            return Comment.objects.filter(author=user).count()

        attributes.setdefault("watches", {Comment: "author"})
        define_badge(slug, tiers=[1], measure=measure, **attributes)
        return measured

    return define


class TestWatchedModels:
    def test_a_saved_comment_checks_its_author_once_the_change_commits(
        self, watcher, person, django_capture_on_commit_callbacks
    ) -> None:
        watcher()

        with django_capture_on_commit_callbacks(execute=True):
            CommentFactory(author=person)

        assert Award.objects.filter(user=person, badge__slug="talker").count() == 1

    def test_nobody_is_checked_before_the_change_commits(
        self, watcher, person, django_capture_on_commit_callbacks
    ) -> None:
        measured = watcher()

        with django_capture_on_commit_callbacks(execute=False):
            CommentFactory(author=person)

        assert measured == []

    def test_a_rolled_back_change_checks_nobody(
        self, watcher, person, django_capture_on_commit_callbacks
    ) -> None:
        measured = watcher()

        with (
            django_capture_on_commit_callbacks(execute=True),
            pytest.raises(RuntimeError),
            transaction.atomic(),
        ):
            CommentFactory(author=person)
            raise RuntimeError

        assert measured == []

    def test_a_deleted_comment_checks_its_author_again(
        self, watcher, person, django_capture_on_commit_callbacks
    ) -> None:
        watcher(revocable=True)
        with django_capture_on_commit_callbacks(execute=True):
            comment = CommentFactory(author=person)
        assert Award.objects.filter(user=person).count() == 1

        with django_capture_on_commit_callbacks(execute=True):
            comment.delete()

        assert Award.objects.filter(user=person).count() == 0

    def test_a_person_saved_as_the_request_user_is_checked(
        self, watcher, person, django_capture_on_commit_callbacks
    ) -> None:
        # A view saves what a person wrote with author=request.user, which is a
        # lazy wrapper around the person and not the user model itself.
        watcher()

        with django_capture_on_commit_callbacks(execute=True):
            CommentFactory(author=SimpleLazyObject(lambda: person))

        assert Award.objects.filter(user=person, badge__slug="talker").count() == 1

    def test_a_path_through_a_relation_leads_to_the_person_it_names(
        self, watcher, person, django_capture_on_commit_callbacks
    ) -> None:
        measured = watcher(watches={Comment: "post__author"})
        post = PostFactory(author=person)

        with django_capture_on_commit_callbacks(execute=True):
            CommentFactory(post=post)

        assert measured == [person.pk]

    def test_a_path_that_leads_to_nothing_checks_nobody(
        self, watcher, person, django_capture_on_commit_callbacks
    ) -> None:
        # The person has never signed in, so last_login is None.
        measured = watcher(watches={Post: "author__last_login"})

        with django_capture_on_commit_callbacks(execute=True):
            PostFactory(author=person)

        assert measured == []

    def test_a_model_no_badge_watches_does_no_work(
        self,
        watcher,
        person,
        django_assert_num_queries,
        django_capture_on_commit_callbacks,
    ) -> None:
        watcher()
        post = PostFactory.build(author=person)

        with (
            django_capture_on_commit_callbacks() as callbacks,
            django_assert_num_queries(1),
        ):
            post.save()

        assert callbacks == []

    def test_a_saved_object_checks_only_the_badges_that_watch_its_model(
        self, watcher, person, django_capture_on_commit_callbacks
    ) -> None:
        watching = watcher()
        elsewhere = watcher("poster", watches={Post: "author"})
        post = PostFactory()

        with django_capture_on_commit_callbacks(execute=True):
            CommentFactory(author=person, post=post)

        assert watching == [person.pk]
        assert elsewhere == []

    def test_a_save_made_while_loading_a_fixture_checks_nobody(
        self, watcher, person, django_capture_on_commit_callbacks
    ) -> None:
        measured = watcher()
        comment = CommentFactory.build(author=person, post=PostFactory())

        with django_capture_on_commit_callbacks(execute=True) as callbacks:
            comment.save_base(raw=True)

        assert callbacks == []
        assert measured == []

    def test_a_person_is_checked_at_most_once_for_each_saved_object(
        self, watcher, person, django_capture_on_commit_callbacks
    ) -> None:
        measured = watcher()

        with django_capture_on_commit_callbacks(execute=True), transaction.atomic():
            CommentFactory.create_batch(2, author=person)

        assert len(measured) <= 2
        assert Award.objects.filter(user=person).count() == 1

    def test_ready_running_twice_connects_each_receiver_once(
        self, watcher, person, django_capture_on_commit_callbacks
    ) -> None:
        measured = watcher()
        apps.get_app_config("mvp_community_badges").ready()

        with django_capture_on_commit_callbacks(execute=True):
            CommentFactory(author=person)

        assert measured == [person.pk]

    def test_a_person_deleted_with_their_comment_is_not_checked(
        self, watcher, person, django_capture_on_commit_callbacks
    ) -> None:
        measured = watcher(revocable=True)
        CommentFactory(author=person)

        with django_capture_on_commit_callbacks(execute=True):
            person.delete()

        assert measured == []
