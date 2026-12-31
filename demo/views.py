"""The demo project's pages."""

from urllib.parse import urlsplit

from django.contrib import messages
from django.contrib.auth import get_user_model
from django.contrib.auth.mixins import LoginRequiredMixin
from django.contrib.auth.models import Group
from django.db.models import Count
from django.http import HttpResponse
from django.shortcuts import get_object_or_404, redirect
from django.urls import reverse
from django.views import View
from generic_notifications import send_notification
from generic_notifications.models import Notification
from generic_notifications.registry import registry

# MVPTemplateView, not TemplateView: it supplies the page title, subtitle and
# breadcrumbs the application shell draws around the content.
from mvp.views import MVPTemplateView
from push_notifications.models import WebPushDevice

from demo.models import Post
from demo.notifications import ReplyReceived
from demo.push_samples import SAMPLES
from mvp_community.integrations.activity.views import ActivityFeedView
from mvp_community.integrations.push.channels import PushChannel


class OverviewView(MVPTemplateView):
    """What this package is, and what it puts on a page."""

    template_name = "demo/overview.html"
    page_title = "Overview"
    page_subtitle = "What this package puts on a page"
    breadcrumbs = [{"text": "Overview"}]


class SendNotificationView(LoginRequiredMixin, View):
    """Send the signed-in person a notification, to watch the bell's count rise."""

    def post(self, request):
        """Send one reply notification and tell the bell to refresh."""
        send_notification(
            recipient=request.user,
            notification_type=ReplyReceived,
            subject="Anna replied to your question",
            text="“I had the same trouble with the dative. Try the second exercise first.”",
            url=reverse("overview"),
        )
        response = HttpResponse(status=204)
        response["HX-Trigger"] = "notifications:changed"
        return response


class PeopleView(MVPTemplateView):
    """Everyone and every group on the demo site, each with its follow control."""

    template_name = "demo/people.html"
    page_title = "People and groups"
    page_lead = "Follow someone or something to see what they do in your feed."
    breadcrumbs = [{"text": "People and groups"}]

    def get_context_data(self, **kwargs):
        """Add the people and the groups."""
        context = super().get_context_data(**kwargs)
        context["people"] = (
            get_user_model().objects.exclude(first_name="").order_by("first_name")
        )
        context["groups"] = Group.objects.order_by("name")
        return context


class PersonView(MVPTemplateView):
    """One person: their follow control, their followers and their activity."""

    template_name = "demo/followable.html"
    breadcrumbs = [{"text": "People and groups", "href": "/people/"}]

    def get_context_data(self, **kwargs):
        """Add the person, and name the page after them."""
        context = super().get_context_data(**kwargs)
        person = get_object_or_404(get_user_model(), pk=self.kwargs["pk"])
        context["object"] = person
        context["kind"] = "Person"
        return context

    def get_page_title(self):
        """Name the page after the person."""
        person = get_object_or_404(get_user_model(), pk=self.kwargs["pk"])
        return person.get_full_name() or str(person)


class GroupView(MVPTemplateView):
    """One group: its follow control, its followers and what happened in it."""

    template_name = "demo/followable.html"
    breadcrumbs = [{"text": "People and groups", "href": "/people/"}]

    def get_context_data(self, **kwargs):
        """Add the group."""
        context = super().get_context_data(**kwargs)
        context["object"] = get_object_or_404(Group, pk=self.kwargs["pk"])
        context["kind"] = "Group"
        return context

    def get_page_title(self):
        """Name the page after the group."""
        return get_object_or_404(Group, pk=self.kwargs["pk"]).name


class GroupActivityView(ActivityFeedView):
    """The public activity around one group."""

    stream = "object"
    page_lead = "Everything that happened in this group."

    def get_stream_object(self):
        """Return the group named in the address."""
        return get_object_or_404(Group, pk=self.kwargs["pk"])

    def get_page_title(self):
        """Name the page after the group."""
        return f"Activity in {self.get_stream_object().name}"


class PushPreviewView(LoginRequiredMixin, MVPTemplateView):
    """How each notification type's push looks on each system, and a way to send one.

    The demo is served over plain HTTP, where a browser cannot turn push on, so
    this page draws each push from the very payload the push channel sends.
    """

    template_name = "demo/push_preview.html"
    page_title = "Push previews"
    page_lead = (
        "How each kind of notification arrives as a push, on each system. "
        "Every preview is drawn from what the site really sends."
    )
    breadcrumbs = [{"text": "Push previews"}]

    def get_context_data(self, **kwargs):
        """Add one preview per type, from the person's latest notification of it."""
        context = super().get_context_data(**kwargs)
        channel = PushChannel()
        previews = []
        for notification_type in registry.get_all_types():
            notification = (
                self.request.user.notifications.filter(
                    notification_type=notification_type.key
                )
                .order_by("-added")
                .first()
            )
            sample = notification is None
            if sample:
                data = SAMPLES.get(notification_type.key, {})
                notification = Notification(
                    pk=0,
                    recipient=self.request.user,
                    notification_type=notification_type.key,
                    subject=data.get("subject", notification_type.name),
                    text=data.get("text", ""),
                    url=data.get("url", ""),
                    metadata=data.get("metadata", {}),
                )
            message = channel.message(notification)
            # The push carries absolute addresses built from the site's
            # domain; the page draws them from whatever host it was opened at.
            shown = dict(message)
            for field in ("icon", "image"):
                if field in shown:
                    shown[field] = urlsplit(shown[field]).path
            previews.append(
                {
                    "type": notification_type,
                    "notification": notification,
                    "sample": sample,
                    "message": shown,
                    "actions": message.get("actions", []),
                }
            )
        context["previews"] = previews
        context["push_on"] = WebPushDevice.objects.filter(
            user=self.request.user, active=True
        ).count()
        return context


class SendPushView(LoginRequiredMixin, View):
    """Send the signed-in person one notification of a type, as a push too."""

    def post(self, request, key):
        """Send it, say so, and come back to its preview.

        Args:
            request: The POST request.
            key: The notification type's key.

        Returns:
            A redirect to the type's preview.
        """
        try:
            notification_type = registry.get_type(key)
        except KeyError:
            return redirect("push_preview")
        data = SAMPLES.get(key, {})
        send_notification(
            recipient=request.user,
            notification_type=notification_type,
            subject=data.get("subject", ""),
            text=data.get("text", ""),
            url=data.get("url", ""),
            metadata=data.get("metadata", {}),
        )
        messages.success(
            request,
            f"Sent a new {notification_type.name.lower()} notification. "
            "Browsers with push turned on show it now.",
        )
        return redirect(f"{reverse('push_preview')}#{key}")


class PostsView(MVPTemplateView):
    """The demo's posts, newest first, and a form to write one.

    The Writer badge counts a person's posts, so writing one here earns it live.
    """

    template_name = "demo/posts.html"
    page_title = "Posts"
    page_lead = "Write a post to earn the Writer badge."
    breadcrumbs = [{"text": "Posts"}]

    def get_context_data(self, **kwargs):
        """Add the newest posts, each with how many comments it has."""
        context = super().get_context_data(**kwargs)
        context["posts"] = (
            Post.objects.select_related("author")
            .annotate(comment_count=Count("comments"))
            .order_by("-created")[:20]
        )
        return context


class WritePostView(LoginRequiredMixin, View):
    """Save a post for the signed-in person, then go back to the Posts page."""

    http_method_names = ["post"]

    def post(self, request):
        """Save the post, unless it has no title.

        Args:
            request: The POST request, with the post's ``title``.

        Returns:
            A redirect to the Posts page.
        """
        title = request.POST.get("title", "").strip()[:120]
        if title:
            Post.objects.create(author=request.user, title=title)
            messages.success(request, "Posted.")
        else:
            messages.warning(request, "Give the post a title.")
        return redirect("posts")
