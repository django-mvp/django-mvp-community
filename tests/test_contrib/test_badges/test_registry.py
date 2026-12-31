"""The badges defined in code, and how the app finds them."""

import json
import subprocess
import sys
import textwrap

import pytest
from django.core.exceptions import ImproperlyConfigured
from django.utils.translation import gettext_lazy

from mvp_community.contrib.badges.definitions import BadgeDefinition

# A fresh interpreter, because the registry fills while the project starts.
# The directory holds one app per argument after it, each with a badges.py.
START = """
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
        *sys.argv[2:],
    ]
)
django.setup()

from mvp_community.contrib.badges.registry import registry

print(json.dumps(sorted(registry.definitions)))
"""


def badge(slug: str = "commenter") -> type[BadgeDefinition]:
    """Build a badge class with this slug."""
    return type("Defined", (BadgeDefinition,), {"slug": slug})


class TestRegister:
    def test_it_returns_the_class_and_stores_one_instance_by_slug(
        self, badge_registry
    ) -> None:
        cls = badge_registry.register(badge("commenter"))

        assert badge_registry.get("commenter").__class__ is cls
        assert badge_registry.all() == [badge_registry.get("commenter")]

    def test_it_is_used_as_a_decorator(self, badge_registry) -> None:
        @badge_registry.register
        class Writer(BadgeDefinition):
            slug = "writer"

        assert Writer is not None
        assert list(badge_registry.definitions) == ["writer"]

    def test_a_missing_slug_names_the_class(self, badge_registry) -> None:
        with pytest.raises(ImproperlyConfigured, match="Defined"):
            badge_registry.register(badge(""))

    def test_a_repeated_slug_names_the_slug(self, badge_registry) -> None:
        badge_registry.register(badge("commenter"))

        with pytest.raises(ImproperlyConfigured, match="commenter"):
            badge_registry.register(badge("commenter"))

    @pytest.mark.parametrize(
        ("field", "value"),
        [
            ("slug", "a" * 51),
            ("name", "n" * 101),
            ("description", "d" * 201),
            ("icon", "i" * 61),
        ],
    )
    def test_a_value_longer_than_its_column_names_the_class_and_field(
        self, badge_registry, field, value
    ) -> None:
        definition = type("Defined", (BadgeDefinition,), {"slug": "ok", field: value})

        with pytest.raises(ImproperlyConfigured, match=rf"Defined\.{field}"):
            badge_registry.register(definition)

    def test_a_lazy_name_is_measured_by_its_text(self, badge_registry) -> None:
        definition = type(
            "Defined",
            (BadgeDefinition,),
            {"slug": "ok", "name": gettext_lazy("n" * 101)},
        )

        with pytest.raises(ImproperlyConfigured, match=r"Defined\.name"):
            badge_registry.register(definition)

    def test_a_slug_that_is_not_a_valid_slug_names_the_class(
        self, badge_registry
    ) -> None:
        with pytest.raises(ImproperlyConfigured, match=r"Defined\.slug"):
            badge_registry.register(badge("two words"))

    def test_a_value_exactly_as_long_as_its_column_is_accepted(
        self, badge_registry
    ) -> None:
        definition = type(
            "Defined",
            (BadgeDefinition,),
            {"slug": "a" * 50, "description": "d" * 200},
        )

        assert badge_registry.register(definition) is definition

    def test_an_unknown_slug_has_no_definition(self, badge_registry) -> None:
        assert badge_registry.get("missing") is None


class TestDiscovery:
    @staticmethod
    def start(tmp_path, apps: dict[str, list[str]]) -> subprocess.CompletedProcess:
        """Start a project whose apps register these slugs in their badges.py."""
        for name, slugs in apps.items():
            package = tmp_path / name
            package.mkdir()
            (package / "__init__.py").write_text("")
            body = "\n".join(
                f"@badges.register\n"
                f"class B{n}(badges.BadgeDefinition):\n"
                f'    slug = "{s}"\n'
                for n, s in enumerate(slugs)
            )
            (package / "badges.py").write_text(
                "from mvp_community.contrib import badges\n\n" + textwrap.dedent(body)
            )
        return subprocess.run(  # noqa: S603 - fixed script, this interpreter
            [sys.executable, "-c", START, str(tmp_path), *apps],
            capture_output=True,
            text=True,
            check=False,
        )

    def test_every_installed_apps_badges_module_is_registered_at_start_up(
        self, tmp_path
    ) -> None:
        result = self.start(
            tmp_path, {"shop": ["buyer"], "forum": ["poster", "reader"]}
        )

        assert result.returncode == 0, result.stderr
        assert json.loads(result.stdout) == ["buyer", "poster", "reader"]

    def test_a_slug_two_apps_share_stops_the_project_starting(self, tmp_path) -> None:
        result = self.start(tmp_path, {"shop": ["buyer"], "forum": ["buyer"]})

        assert result.returncode != 0
        assert "ImproperlyConfigured" in result.stderr
        assert "buyer" in result.stderr
