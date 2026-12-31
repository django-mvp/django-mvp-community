"""The badges defined in code, found in each app's ``badges.py``."""

from __future__ import annotations

from django.core.exceptions import ImproperlyConfigured, ValidationError
from django.core.validators import validate_slug

from .definitions import BadgeDefinition


class BadgeRegistry:
    """Every badge defined in code, by slug, in the order they were registered."""

    def __init__(self):
        """Start empty."""
        self.definitions: dict[str, BadgeDefinition] = {}

    def register(self, cls: type[BadgeDefinition]) -> type[BadgeDefinition]:
        """Register a badge class. Use it as a decorator.

        Args:
            cls: A ``BadgeDefinition`` subclass with a slug.

        Returns:
            The class, unchanged.

        Raises:
            ImproperlyConfigured: When the slug is empty, not a valid slug or already
                taken, or a value is longer than the column that stores it.
        """
        if not cls.slug:
            raise ImproperlyConfigured(f"{cls.__name__} needs a slug.")
        self.check_fits(cls)
        if cls.slug in self.definitions:
            raise ImproperlyConfigured(f"Two badges have the slug {cls.slug!r}.")
        self.definitions[cls.slug] = cls()
        return cls

    def check_fits(self, cls: type[BadgeDefinition]) -> None:
        """Check a badge's slug, name, description and icon fit the row that stores them.

        A lazy name is measured as its text in the source language.

        Args:
            cls: A ``BadgeDefinition`` subclass with a slug.

        Raises:
            ImproperlyConfigured: When the slug is not a valid slug, or a value is
                longer than its column.
        """
        # Imported here because the models cannot load until the apps are ready.
        from .models import Badge

        try:
            validate_slug(cls.slug)
        except ValidationError as error:
            raise ImproperlyConfigured(
                f"{cls.__name__}.slug {cls.slug!r} must use only letters, numbers, "
                "hyphens and underscores."
            ) from error
        for field in ("slug", "name", "description", "icon"):
            text = str(getattr(cls, field))
            limit = Badge._meta.get_field(field).max_length  # type: ignore[union-attr]
            if limit is not None and len(text) > limit:
                raise ImproperlyConfigured(
                    f"{cls.__name__}.{field} is {len(text)} characters long, and a "
                    f"badge's {field} holds at most {limit}."
                )

    def get(self, slug: str) -> BadgeDefinition | None:
        """Return the badge defined in code with this slug, or None.

        Args:
            slug: The badge's slug.

        Returns:
            The definition, or None.
        """
        return self.definitions.get(slug)

    def all(self) -> list[BadgeDefinition]:
        """Return every badge defined in code.

        Returns:
            The definitions, in the order they were registered.
        """
        return list(self.definitions.values())


registry = BadgeRegistry()
register = registry.register
