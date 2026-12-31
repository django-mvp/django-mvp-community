"""Keeping the stored badges in step with the badges defined in code."""

from __future__ import annotations

from .models import Badge
from .registry import registry


class BadgeChecker:
    """Measures people against the badges defined in code, and awards what they reached."""

    def sync(self) -> dict[str, Badge]:
        """Give every badge defined in code its row, and keep the row in step.

        A row's ``enabled`` is staff's to change and is never touched.

        Returns:
            The rows of the badges defined in code, by slug.
        """
        rows = {}
        for definition in registry.all():
            wanted = {
                "origin": Badge.Origin.CODE,
                "name": str(definition.name),
                "description": str(definition.description),
                "icon": definition.icon,
                "secret": definition.secret,
            }
            row = Badge.objects.get_or_create(slug=definition.slug, defaults=wanted)[0]
            changed = [f for f, value in wanted.items() if getattr(row, f) != value]
            if changed:
                for field in changed:
                    setattr(row, field, wanted[field])
                row.save(update_fields=changed)
            rows[definition.slug] = row
        return rows
