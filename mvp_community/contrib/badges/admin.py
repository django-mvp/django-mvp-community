"""Badges in the admin: create badges, switch them off, and award them by hand."""

from django import forms
from django.contrib import admin
from django.urls import reverse
from django.utils.html import format_html
from django.utils.translation import gettext_lazy as _

from .models import Award, Badge, Progress


@admin.register(Badge)
class BadgeAdmin(admin.ModelAdmin):
    """Badges from code are switched on or off here; badges from the admin are written here."""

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
        """Return the tiers and their thresholds."""
        return ", ".join(f"{tier} ({tier.threshold})" for tier in obj.tiers)

    @admin.display(description=_("award it"))
    def award_link(self, obj):
        """Link to awarding this badge by hand."""
        if not obj.pk or obj.origin != Badge.Origin.ADMIN:
            return _("Earned by what people do, never by hand.")
        url = reverse("admin:mvp_community_badges_award_add") + f"?badge={obj.pk}"
        return format_html('<a href="{}">{}</a>', url, _("Award this badge to someone"))

    def get_fields(self, request, obj=None):
        """Show what the code defines as read-only, and the rest as fields."""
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
            "award_link",
        ]

    def get_readonly_fields(self, request, obj=None):
        """Lock what the code defines."""
        if obj and obj.origin == Badge.Origin.CODE:
            return ["display_name", "slug", "tier_list", "secret", "award_count"]
        return ["award_count", "award_link"]

    def get_prepopulated_fields(self, request, obj=None):
        """Fill the slug from the name while the badge is new."""
        return {} if obj else self.prepopulated_fields

    def has_delete_permission(self, request, obj=None):
        """Refuse to delete a badge defined in code: the next sync brings it back."""
        if obj and obj.origin == Badge.Origin.CODE:
            return False
        return super().has_delete_permission(request, obj)


class AwardForm(forms.ModelForm):
    """Awarding a badge by hand: a person and a badge from the admin."""

    class Meta:
        model = Award
        fields = ["user", "badge"]

    def __init__(self, *args, **kwargs):
        """Offer only the badges awarded by hand."""
        super().__init__(*args, **kwargs)
        self.fields["badge"].queryset = Badge.objects.filter(
            origin=Badge.Origin.ADMIN, enabled=True
        )

    def clean(self):
        """Refuse a badge the person holds already."""
        data = super().clean()
        if (
            data.get("user")
            and data.get("badge")
            and Award.objects.filter(
                user=data["user"], badge=data["badge"], object_id__isnull=True
            ).exists()
        ):
            raise forms.ValidationError(_("This person already has that badge."))
        return data


@admin.register(Award)
class AwardAdmin(admin.ModelAdmin):
    """Every award. Adding one awards a badge by hand; deleting one takes it back."""

    list_display = [
        "user",
        "badge",
        "tier_label",
        "earned_for",
        "awarded_at",
        "awarded_by",
        "featured",
        "hidden",
    ]
    list_filter = ["badge", "featured", "hidden"]
    list_select_related = ["user", "badge", "awarded_by"]
    autocomplete_fields = ["user"]
    date_hierarchy = "awarded_at"

    @admin.display(description=_("tier"))
    def tier_label(self, obj):
        """Return the tier's name, or a dash for a badge with one tier."""
        tier = obj.tier_info
        return "—" if not tier or tier.only else str(tier)

    def get_form(self, request, obj=None, **kwargs):
        """Use the hand-awarding form to add."""
        if obj is None:
            kwargs["form"] = AwardForm
        return super().get_form(request, obj, **kwargs)

    def get_fields(self, request, obj=None):
        """Ask for a person and a badge to add; show everything, read only, after."""
        if obj is None:
            return ["user", "badge"]
        return [
            "user",
            "badge",
            "tier_label",
            "earned_for",
            "awarded_at",
            "awarded_by",
            "featured",
            "hidden",
        ]

    def get_readonly_fields(self, request, obj=None):
        """Nothing is changed on an award once given: take it back and award again."""
        if obj is None:
            return []
        return self.get_fields(request, obj)

    def get_changeform_initial_data(self, request):
        """Pick the badge the Badge page's link names."""
        return {"badge": request.GET.get("badge")}

    def save_model(self, request, obj, form, change):
        """Record who awarded it, then count it and announce it."""
        if change:
            return
        obj.awarded_by = request.user
        super().save_model(request, obj, form, change)
        Award.objects.announce(obj)

    def delete_model(self, request, obj):
        """Take the award back, saying so."""
        Award.objects.filter(pk=obj.pk).revoke()

    def delete_queryset(self, request, queryset):
        """Take the awards back, saying so for each."""
        queryset.revoke()


@admin.register(Progress)
class ProgressAdmin(admin.ModelAdmin):
    """How far each person is towards each badge's next tier. Kept by the app."""

    list_display = ["user", "badge", "value", "updated"]
    list_filter = ["badge"]
    list_select_related = ["user", "badge"]

    def has_add_permission(self, request):
        """Progress is measured, never typed."""
        return False

    def has_change_permission(self, request, obj=None):
        """Progress is measured, never typed."""
        return False
