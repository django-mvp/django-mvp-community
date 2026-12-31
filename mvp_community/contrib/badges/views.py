"""The Badges page in the Account Center, its choices, and the page of every badge."""

from django.contrib import messages
from django.contrib.auth.mixins import LoginRequiredMixin
from django.shortcuts import get_object_or_404, redirect
from django.urls import NoReverseMatch, reverse
from django.utils.translation import gettext_lazy as _
from django.views import View
from mvp.views import MVPListView, MVPTemplateView

from .models import Award, Badge
from .people import PersonBadges, badge_setting


def badge_list_url():
    """Return the address of the page of every badge, when the project mounted one."""
    try:
        return reverse(badge_setting("list_url"))
    except NoReverseMatch:
        return ""


class AccountBadgesView(LoginRequiredMixin, MVPTemplateView):
    """The signed-in person's badges: earned, in progress, featured and hidden."""

    template_name = "mvp_community/badges/account.html"
    page_title = _("Badges")
    breadcrumbs = [{"text": _("Account Center")}, {"text": _("Badges")}]

    def get_context_data(self, **kwargs):
        """Add the person's badges."""
        context = super().get_context_data(**kwargs)
        context["mine"] = PersonBadges(self.request.user)
        context["badge_list_url"] = badge_list_url()
        return context


class AwardChoiceView(LoginRequiredMixin, View):
    """Feature a badge on the person's profile, or hide it, and come back."""

    http_method_names = ["post"]

    def post(self, request, slug, choice):
        """Apply the choice to every award the person holds of the badge.

        Args:
            request: The request, whose ``on`` is "1" to turn the choice on.
            slug: The badge's slug.
            choice: "feature" or "hide".

        Returns:
            A redirect to the Badges page.
        """
        badge = get_object_or_404(Badge, slug=slug, enabled=True)
        awards = Award.objects.filter(user=request.user, badge=badge)
        if not awards.exists():
            return redirect("mvp_community_badges:mine")
        on = request.POST.get("on") == "1"
        name = badge.display_name
        if choice == "feature" and on:
            mine = PersonBadges(request.user)
            if not mine.can_feature_more:
                messages.warning(
                    request,
                    _("You can feature %(limit)s badges. Stop featuring one first.")
                    % {"limit": mine.featured_limit},
                )
                return redirect("mvp_community_badges:mine")
            awards.update(featured=True, hidden=False)
            messages.success(
                request, _("%(badge)s is on your profile.") % {"badge": name}
            )
        elif choice == "feature":
            awards.update(featured=False)
            messages.success(
                request, _("%(badge)s is no longer featured.") % {"badge": name}
            )
        elif choice == "hide" and on:
            awards.update(hidden=True, featured=False)
            messages.success(
                request, _("%(badge)s is hidden from your profile.") % {"badge": name}
            )
        else:
            awards.update(hidden=False)
            messages.success(
                request, _("%(badge)s shows on your profile again.") % {"badge": name}
            )
        return redirect(f"{reverse('mvp_community_badges:mine')}#badge-{badge.slug}")


class BadgeListView(MVPListView):
    """Every badge, with how many people earned it, mounted where the project likes."""

    model = Badge
    template_name = "mvp_community/badges/list.html"
    paginate_by = 30
    page_title = _("Badges")

    def get_queryset(self):
        """Return the enabled badges, the most earned first."""
        return Badge.objects.filter(enabled=True).order_by("-award_count", "slug")

    def get_context_data(self, **kwargs):
        """Add the signed-in person's tier of each badge."""
        context = super().get_context_data(**kwargs)
        tiers = PersonBadges(self.request.user).top_tiers
        for badge in context["page_obj"]:
            badge.held = tiers.get(badge.pk)
        return context
