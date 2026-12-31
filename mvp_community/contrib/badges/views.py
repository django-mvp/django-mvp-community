"""The Badges page in the Account Center, and the page of every badge."""

from django.contrib import messages
from django.contrib.auth.mixins import LoginRequiredMixin
from django.db import transaction
from django.shortcuts import redirect
from django.urls import reverse
from django.utils.translation import gettext_lazy as _
from django.views import View
from mvp.views import MVPListView, MVPTemplateView

from . import conf
from .models import Award, Badge
from .people import PersonBadges

CHOICES = {
    ("feature", True): (
        {"featured": True, "hidden": False},
        _("%(badge)s is on your profile."),
    ),
    ("feature", False): ({"featured": False}, _("%(badge)s is no longer featured.")),
    ("hide", True): (
        {"hidden": True, "featured": False},
        _("%(badge)s is hidden from your profile."),
    ),
    ("hide", False): ({"hidden": False}, _("%(badge)s shows on your profile again.")),
}


class AccountBadgesView(LoginRequiredMixin, MVPTemplateView):
    """The signed-in person's badges: earned, and in progress."""

    template_name = "mvp_community/badges/account.html"
    page_title = _("Badges")
    breadcrumbs = [{"text": _("Account Center")}, {"text": _("Badges")}]

    def get_context_data(self, **kwargs):
        """Add the person's badges and the name of the route of every badge."""
        context = super().get_context_data(**kwargs)
        mine = PersonBadges(self.request.user)
        context["mine"] = mine
        context["featured_count"] = len(mine.featured(self.request.user))
        context["list_name"] = conf.setting("list_url")
        return context


class AwardChoiceView(LoginRequiredMixin, View):
    """Feature a badge on the person's profile, or hide it, and come back.

    A badge that does not exist, is turned off or is not held gets the same
    answer, so the page cannot be used to find a secret badge.
    """

    http_method_names = ["post"]

    def post(self, request, slug, choice):
        """Apply the choice to every award the person holds of the badge.

        Args:
            request: The request, whose ``on`` is "1" to turn the choice on and
                anything else to turn it off.
            slug: The badge's slug.
            choice: "feature" or "hide".

        Returns:
            A redirect to the Badges page, to the badge's row when it changed.
        """
        page = reverse("mvp_community_badges:mine")
        badge = Badge.objects.filter(slug=slug, enabled=True).first()
        awards = Award.objects.filter(user=request.user, badge=badge)
        if badge is None or not awards.exists():
            messages.warning(request, _("You do not hold that badge."))
            return redirect(page)
        on = request.POST.get("on") == "1"
        update, message = CHOICES[choice, on]
        if choice == "feature" and on:
            # The person's awards are locked first, so a second request made at
            # the same time counts after this one has committed.
            with transaction.atomic():
                list(Award.objects.select_for_update().filter(user=request.user))
                people = PersonBadges(request.user)
                if not people.can_feature_more:
                    messages.warning(
                        request,
                        _("You can feature %(limit)s badges. Stop featuring one first.")
                        % {"limit": people.featured_limit},
                    )
                    return redirect(page)
                awards.update(**update)
        else:
            awards.update(**update)
        messages.success(request, message % {"badge": badge.display_name})
        return redirect(f"{page}#badge-{badge.slug}")


class BadgeListView(MVPListView):
    """The page of every badge, open to anyone, which a project mounts where it likes.

    It lists the enabled badges, the most earned first, with what each takes and
    how many people hold it. A signed-in viewer also sees their highest tier of
    each. A secret badge the viewer does not hold shows as a lock and a count.
    Name its route in ``MVP_COMMUNITY_BADGES["list_url"]`` so the Badges page
    can link here. Options such as ``page_lead`` pass through ``as_view()``.
    """

    template_name = "mvp_community/badges/list.html"
    paginate_by = 30
    page_title = _("Badges")
    breadcrumbs = [{"text": _("Badges")}]

    def get_queryset(self):
        """Return the enabled badges, the most earned first and then by slug."""
        return Badge.objects.filter(enabled=True).order_by("-award_count", "slug")

    def get_context_data(self, **kwargs):
        """Add the viewer's highest tier of each badge they hold.

        Each badge on the page gets its tier as ``held``, and ``held`` in the
        context maps every badge the viewer holds to its tier. A signed-out
        viewer holds none and costs no query.
        """
        context = super().get_context_data(**kwargs)
        held = PersonBadges(self.request.user).top_tiers
        for badge in context["page_obj"] or []:
            badge.held = held.get(badge.pk)
        context["held"] = held
        return context
