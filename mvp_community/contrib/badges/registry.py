"""The badges defined in code, found in each app's ``badges.py``."""

from __future__ import annotations

from django.core.exceptions import ImproperlyConfigured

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
            ImproperlyConfigured: When the slug is empty or already taken.
        """
        if not cls.slug:
            raise ImproperlyConfigured(f"{cls.__name__} needs a slug.")
        if cls.slug in self.definitions:
            raise ImproperlyConfigured(f"Two badges have the slug {cls.slug!r}.")
        self.definitions[cls.slug] = cls()
        return cls

    def get(self, slug: str) -> BadgeDefinition | None:
        """Return the badge defined in code with this slug, or None."""
        return self.definitions.get(slug)

    def all(self) -> list[BadgeDefinition]:
        """Return every badge defined in code."""
        return list(self.definitions.values())

    def watching(self, model: type) -> list[BadgeDefinition]:
        """Return the badges that watch a model."""
        return [d for d in self.definitions.values() if model in d.watches]

    def watched_models(self) -> set[type]:
        """Return every model some badge watches."""
        return {model for d in self.definitions.values() for model in d.watches}


registry = BadgeRegistry()
register = registry.register
