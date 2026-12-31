"""The Badges page in the Account Center and its choices.

Include this at the root, ``path("", include(...))``. The page of every badge
is a view the project mounts itself, ``BadgeListView``, at an address of its
choosing; name the route in ``MVP_COMMUNITY_BADGES["list_url"]``, "badges" by
default, so the Badges page can link to it.
"""

from django.urls import include, path

from . import views

pages = [
    path("account/badges/", views.AccountBadgesView.as_view(), name="mine"),
    path(
        "account/badges/<slug:slug>/<str:choice>/",
        views.AwardChoiceView.as_view(),
        name="choice",
    ),
]

urlpatterns = [path("", include((pages, "mvp_community_badges")))]
