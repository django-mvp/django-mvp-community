"""The activity extra's views, over django-activity-stream's own queries."""

from actstream import views as actstream_views
from actstream.models import Action, Follow
from actstream.registry import registry
from django.contrib.auth.decorators import login_required
from django.contrib.auth.mixins import LoginRequiredMixin
from django.contrib.auth.views import redirect_to_login
from django.contrib.contenttypes.models import ContentType
from django.core.exceptions import ImproperlyConfigured, ObjectDoesNotExist
from django.http import Http404, HttpResponseRedirect
from django.shortcuts import render
from django.urls import reverse
from django.utils.http import url_has_allowed_host_and_scheme
from django.utils.translation import gettext_lazy as _
from django.views import View
from django.views.decorators.csrf import csrf_protect
from django.views.decorators.http import require_POST
from mvp.views import MVPListView

from .followable import NotFollowable
from .streams import followed_activity


@login_required
@require_POST
@csrf_protect
def follow_unfollow(request, *args, **kwargs):
    """Follow or stop following an object, behind the four follow routes.

    django-activity-stream's own view skips the CSRF check, answers any method
    and redirects to any ``next`` address. This one takes a POST with a CSRF
    token only, and returns to ``next`` only when it is an address on this site,
    or else to the following page.

    Args:
        request: The request, with an optional ``next`` parameter.
        *args: Positional arguments from the URL.
        **kwargs: The route's arguments, passed to django-activity-stream's view.

    Returns:
        django-activity-stream's response, or a redirect when ``next`` is given.
    """
    response = actstream_views.follow_unfollow(request, *args, **kwargs)
    address = request.GET.get("next", request.POST.get("next"))
    if not address:
        return response
    if not url_has_allowed_host_and_scheme(
        address, allowed_hosts={request.get_host()}, require_https=request.is_secure()
    ):
        address = reverse("mvp_community_activity:following")
    return HttpResponseRedirect(address)


class ActivityFeedView(MVPListView):
    """A feed of public activity, which a host project mounts where it likes.

    Set ``stream`` as a class attribute or as an ``as_view()`` argument:

    - ``"following"`` (the default): the public activity of what the signed-in
      person follows, never their own. A signed-out visitor is sent to sign in.
    - ``"site"``: the public activity of the whole site.
    - ``"object"``: the public activity around the object ``get_stream_object``
      returns.

    ``verb``, when set, limits the feed to that kind of activity.
    """

    model = Action
    template_name = "mvp_community/activity/feed.html"
    paginate_by = 20
    page_title = _("Activity")
    stream = "following"
    verb = ""

    def dispatch(self, request, *args, **kwargs):
        """Send a signed-out visitor to sign in when the feed is a person's own.

        Args:
            request: The request.
            *args: Positional arguments from the URL.
            **kwargs: Keyword arguments from the URL.

        Returns:
            The feed, or a redirect to the sign-in page.
        """
        if self.stream == "following" and not request.user.is_authenticated:
            return redirect_to_login(request.get_full_path())
        return super().dispatch(request, *args, **kwargs)

    def get_stream_object(self):
        """Return the object an ``"object"`` feed is about.

        Returns:
            The person or object whose activity to list.

        Raises:
            ImproperlyConfigured: Always, until a subclass overrides it.
        """
        raise ImproperlyConfigured(
            f"{type(self).__name__} streams an object, so it needs get_stream_object() "
            "to return one."
        )

    def get_queryset(self):
        """Return django-activity-stream's stream, newest first.

        Returns:
            The public activity the view's ``stream`` and ``verb`` select.

        Raises:
            ImproperlyConfigured: When ``stream`` is not one of the three.
        """
        arguments = {"verb": self.verb} if self.verb else {}
        if self.stream == "following":
            return followed_activity(self.request.user, **arguments)
        if self.stream == "site":
            # Unlike the other streams, public() does not fetch each action's
            # actor, target and action object in bulk.
            return Action.objects.public(**arguments).fetch_generic_relations()
        if self.stream == "object":
            return Action.objects.any(self.get_stream_object(), **arguments)
        raise ImproperlyConfigured(
            f"{type(self).__name__}.stream must be 'following', 'site' or 'object', not {self.stream!r}."
        )


class FollowingView(LoginRequiredMixin, MVPListView):
    """Everything the signed-in person follows, newest first."""

    model = Follow
    template_name = "mvp_community/activity/following.html"
    paginate_by = 20
    page_title = _("Following")
    page_lead = _("The people and things whose activity reaches your feed.")
    breadcrumbs = [{"text": _("Account Center")}, {"text": _("Following")}]

    def get_queryset(self):
        """Return the signed-in person's follows, newest first.

        Returns:
            django-activity-stream's follows of the signed-in person.
        """
        return Follow.objects.following_qs(self.request.user).order_by("-started")


class FollowControlView(LoginRequiredMixin, View):
    """The follow control of one object on its own, for htmx to swap in after a click."""

    http_method_names = ["get", "head", "options"]
    template_name = "mvp_community/activity/follow_control.html"

    def get_object(self, content_type_id, object_id):
        """Return the object the control belongs to.

        Args:
            content_type_id: The primary key of the object's content type.
            object_id: The object's primary key, as it appears in the address.

        Returns:
            The object, when its model is registered with django-activity-stream
            and followable.

        Raises:
            Http404: When the type, the model's registration or the object is missing.
        """
        content_type = ContentType.objects.filter(pk=content_type_id).first()
        model = content_type.model_class() if content_type else None
        if model is None or model not in registry or model in NotFollowable.models:
            raise Http404("No such followable type.")
        try:
            return model._default_manager.get(pk=object_id)
        except (ObjectDoesNotExist, ValueError, TypeError) as error:
            raise Http404("No such object.") from error

    def get(self, request, content_type_id, object_id):
        """Draw the follow control.

        Args:
            request: The request, whose ``next`` parameter is the page the control sits on.
            content_type_id: The primary key of the object's content type.
            object_id: The object's primary key.

        Returns:
            The control, without the page around it.
        """
        page = request.GET.get("next", "")
        if not url_has_allowed_host_and_scheme(
            page, allowed_hosts={request.get_host()}, require_https=request.is_secure()
        ):
            page = "/"
        return render(
            request,
            self.template_name,
            {"object": self.get_object(content_type_id, object_id), "next": page},
        )
