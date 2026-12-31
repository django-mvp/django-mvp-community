"""A urlconf like the suite's, for a project that does not include the badges URLs."""

from django.urls import path

from mvp_community.contrib.badges.views import BadgeListView
from tests.urls import urlpatterns as suite_urlpatterns


def includes_badges(pattern) -> bool:
    module = getattr(pattern, "urlconf_name", None)
    return getattr(module, "__name__", "") == "mvp_community.contrib.badges.urls"


urlpatterns = [
    *(pattern for pattern in suite_urlpatterns if not includes_badges(pattern)),
    path("every-badge/", BadgeListView.as_view(), name="every_badge"),
]
