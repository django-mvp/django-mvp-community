"""The Badges page in the Account Center."""

from django.contrib.auth.mixins import LoginRequiredMixin
from django.utils.translation import gettext_lazy as _
from mvp.views import MVPTemplateView

from . import conf
from .people import PersonBadges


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
