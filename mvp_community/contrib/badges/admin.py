"""Badges in the admin: create badges, switch them off, and award them by hand."""

from django import forms
from django.conf import settings
from django.contrib import admin, messages
from django.core.exceptions import ValidationError
from django.http import HttpResponseRedirect
from django.urls import reverse
from django.utils.html import format_html
from django.utils.translation import gettext_lazy as _
from easy_icons.utils import resolve_icons

from .models import Award, Badge, Progress


class BadgeForm(forms.ModelForm):
    """A badge made in the admin, whose icon must be one the site has registered."""

    class Meta:
        model = Badge
        fields = "__all__"

    def clean_icon(self):
        """Refuse an icon name the site's icon settings do not list.

        Returns:
            The icon's name, which may be empty for the default icon.

        Raises:
            ValidationError: When no configured icon renderer lists the name.
        """
        name = self.cleaned_data["icon"]
        if name and not any(
            name in resolve_icons(config, renderer)
            for renderer, config in getattr(settings, "EASY_ICONS", {}).items()
            if isinstance(config, dict) and not renderer.isupper()
        ):
            raise ValidationError(
                _("There is no icon named %(name)s in the site's icon settings."),
                code="unknown_icon",
                params={"name": name},
            )
        return name


@admin.register(Badge)
class BadgeAdmin(admin.ModelAdmin):
    """Badges made here are written here; a badge from the code is only switched."""

    form = BadgeForm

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

    @admin.display(description=_("award it"))
    def award_link(self, obj):
        """Return a link to awarding this badge by hand.

        Args:
            obj: The badge.

        Returns:
            The link.
        """
        url = reverse("admin:mvp_community_badges_award_add") + f"?badge={obj.pk}"
        return format_html('<a href="{}">{}</a>', url, _("Award this badge to someone"))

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
                "award_link",
            ]
        return [
            "name",
            "slug",
            "description",
            "icon",
            "enabled",
            "secret",
            "award_count",
            *(["award_link"] if obj else []),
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
                "award_link",
            ]
        return ["award_count", "award_link"]

    def get_prepopulated_fields(self, request, obj=None):
        """Fill the slug from the name while the badge is new."""
        return {} if obj else self.prepopulated_fields

    def has_delete_permission(self, request, obj=None):
        """Refuse to delete a badge while the code defines it, for sync restores it."""
        if obj and obj.definition:
            return False
        return super().has_delete_permission(request, obj)


class AwardForm(forms.ModelForm):
    """Awarding by hand: a person, and one choice of badge and tier."""

    choice = forms.ChoiceField(
        label=_("badge and tier"),
        help_text=_("Every badge that is on, with each of its tiers."),
    )

    class Meta:
        model = Award
        fields = ["user"]

    def __init__(self, *args, **kwargs):
        """Offer each enabled badge, and each tier of one that has several."""
        super().__init__(*args, **kwargs)
        self.options = {}
        choices = [("", "---------")]
        enabled = sorted(
            Badge.objects.filter(enabled=True),
            key=lambda badge: str(badge.display_name).casefold(),
        )
        for badge in enabled:
            tiers = badge.tiers
            options = []
            for tier in tiers:
                value = f"{badge.pk}:{tier.number}"
                self.options[value] = (badge, tier.number)
                options.append((value, str(tier if len(tiers) > 1 else badge)))
            choices.append((str(badge), options) if len(tiers) > 1 else options[0])
        self.fields["choice"].choices = choices

    def clean_choice(self):
        """Return the badge and the tier's position the choice stands for."""
        return self.options[self.cleaned_data["choice"]]

    def clean(self):
        """Refuse a tier the person holds already."""
        data = super().clean()
        person, chosen = data.get("user"), data.get("choice")
        if person and chosen:
            badge, tier = chosen
            held = Award.objects.filter(
                user=person, badge=badge, tier=tier, object_id__isnull=True
            )
            if held.exists():
                self.add_error(
                    "choice",
                    ValidationError(
                        _("This person already has that badge and tier."),
                        code="already_held",
                    ),
                )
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

    def get_queryset(self, request):
        """Fetch what each award was earned for with one query for each type."""
        return super().get_queryset(request).prefetch_related("earned_for")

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
        """Ask for a person and a choice to add; show the award, read only, after."""
        if obj is None:
            return ["user", "choice"]
        return [
            "user",
            "badge",
            "tier_label",
            "earned_for",
            "awarded_at",
            "awarded_by",
            "by_hand",
            "featured",
            "hidden",
        ]

    def get_readonly_fields(self, request, obj=None):
        """Lock an award once given: take it back and award again."""
        return self.get_fields(request, obj) if obj else []

    def get_changeform_initial_data(self, request):
        """Choose the first tier of the badge that the badge page's link names."""
        badge = request.GET.get("badge", "")
        return {"choice": f"{badge}:1"} if badge.isdigit() else {}

    def save_model(self, request, obj, form, change):
        """Award the chosen tier through ``grant``, which counts and announces it.

        Args:
            request: The request of the staff member awarding it.
            obj: The unsaved award the form built, which takes the new award's key
                so the response can link to it.
            form: The validated form.
            change: True when an award is being changed, which is never saved.
        """
        if change:
            return
        badge, tier = form.cleaned_data["choice"]
        award = Award.objects.grant(obj.user, badge, tier=tier, by=request.user)
        if award is None:
            return
        obj.pk, obj.badge, obj.tier = award.pk, badge, tier
        obj._state.adding = False

    def log_addition(self, request, obj, message):
        """Log the addition, unless another award took the tier first."""
        if obj.pk is not None:
            return super().log_addition(request, obj, message)
        return None

    def response_add(self, request, obj, post_url_continue=None):
        """Send staff back to the form when another award took the tier first."""
        if obj.pk is None:
            self.message_user(
                request,
                _("This person already has that badge and tier."),
                messages.ERROR,
            )
            return HttpResponseRedirect(request.path)
        return super().response_add(request, obj, post_url_continue)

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

    def has_delete_permission(self, request, obj=None):
        """Refuse deleting progress from its own pages, but not along with its owner.

        Django asks this of every model a deletion cascades to, so refusing
        everywhere would stop staff deleting a badge or a person who has progress.
        """
        match = request.resolver_match
        if match is None or not match.url_name:
            return False
        return not match.url_name.startswith("mvp_community_badges_progress_")
