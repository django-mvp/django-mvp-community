"""The activity extra's routes.

Include this at the root, ``path("", include(...))``, as django-mvp's own URLs
are: each route chooses its own address.

Only django-activity-stream's four follow routes are taken from its URLconf.
The rest of it also shows actions that are not public and lists anyone's
follows to anyone. The follow routes keep their own names, with no namespace,
because django-activity-stream's template tags reverse them by those names. They
answer "not found" for a model that is not followable, and lead to this
package's ``follow_unfollow``, which takes a POST with a CSRF token only and
redirects only within the site.
"""

from actstream import urls as actstream_urls
from django.urls import include, path

from . import views
from .followable import FollowRoutePattern

FOLLOW_ROUTES = {
    "actstream_follow",
    "actstream_follow_all",
    "actstream_unfollow",
    "actstream_unfollow_all",
}

pages = [
    path(
        "account/following/",
        views.FollowingView.as_view(),
        name="following",
    ),
    path(
        "activity/control/<int:content_type_id>/<str:object_id>/",
        views.FollowControlView.as_view(),
        name="follow_control",
    ),
]

follow_routes = [
    FollowRoutePattern.guard(route, views.follow_unfollow)
    for route in actstream_urls.urlpatterns
    if getattr(route, "name", None) in FOLLOW_ROUTES
]

urlpatterns = [
    path("", include((pages, "mvp_community_activity"))),
    path("activity/", include(follow_routes)),
]
