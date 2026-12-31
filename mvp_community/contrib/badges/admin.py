"""Badges in the admin: create badges, switch them off, and award them by hand."""

from django.contrib import admin
from django.utils.translation import gettext_lazy as _

from .models import Badge


@admin.register(Badge)
class BadgeAdmin(admin.ModelAdmin):
    """Badges made here are written here; a badge from the code is only switched."""

    list_display = [
        "display_name",
        "slug",
        "origin",
        "enabled",
        "secret",
        "award_count",
    ]
    list_filter = ["origin", "enabled", "secret"]
    list_editable = ["enabled"]
    search_fields = ["slug", "name"]
    prepopulated_fields = {"slug": ["name"]}

    @admin.display(description=_("name"), ordering="name")
    def display_name(self, obj):
        """Return the name, from the code where the badge is defined there."""
        return obj.display_name

    @admin.display(description=_("tiers"))
    def tier_list(self, obj):
        """Return the badge's tiers with their thresholds.

        Args:
            obj: The badge.

        Returns:
            The tiers, lowest first.
        """
        return ", ".join(f"{tier} ({tier.threshold})" for tier in obj.tiers)

    def get_fields(self, request, obj=None):
        """Show a code badge's definition, and a badge made here as fields."""
        if obj and obj.origin == Badge.Origin.CODE:
            return [
                "display_name",
                "slug",
                "tier_list",
                "enabled",
                "secret",
                "award_count",
            ]
        return [
            "name",
            "slug",
            "description",
            "icon",
            "enabled",
            "secret",
            "award_count",
        ]

    def get_readonly_fields(self, request, obj=None):
        """Lock what the code defines, and the count the app keeps."""
        if obj and obj.origin == Badge.Origin.CODE:
            return [
                "display_name",
                "slug",
                "tier_list",
                "secret",
                "award_count",
            ]
        return ["award_count"]

    def get_prepopulated_fields(self, request, obj=None):
        """Fill the slug from the name while the badge is new."""
        return {} if obj else self.prepopulated_fields

    def has_delete_permission(self, request, obj=None):
        """Refuse to delete a badge while the code defines it: sync would bring it back."""
        if obj and obj.definition:
            return False
        return super().has_delete_permission(request, obj)
