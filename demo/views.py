"""The demo project's pages."""

from urllib.parse import urlsplit

from django.contrib import messages
from django.contrib.auth import get_user_model
from django.contrib.auth.mixins import LoginRequiredMixin
from django.contrib.auth.models import Group
from django.http import HttpResponse
from django.shortcuts import get_object_or_404, redirect
from django.urls import reverse
from django.utils import timezone
from django.views import View
from generic_notifications import send_notification
from generic_notifications.models import Notification
from generic_notifications.registry import registry

# MVPTemplateView, not TemplateView: it supplies the page title, subtitle and
# breadcrumbs the application shell draws around the content.
from mvp.views import MVPTemplateView
from push_notifications.models import WebPushDevice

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


class PracticeView(LoginRequiredMixin, MVPTemplateView):
    """A stand-in for the thing a practice reminder nudges toward: log a practice."""

    template_name = "demo/practice.html"
    page_title = "Practice"
    page_lead = "The demo's stand-in for a practice. Logging one keeps today's practice reminder quiet."

    def get_context_data(self, **kwargs):
        """The last two weeks, and whether today is logged."""
        from datetime import timedelta

        from reminders_prototype.schedule import DAY_SHORT, user_timezone

        context = super().get_context_data(**kwargs)
        today = timezone.now().astimezone(user_timezone(self.request.user)).date()
        logged = set(self.request.user.practice_days.values_list("day", flat=True))
        context["days"] = [
            {"day": d, "short": DAY_SHORT[d.weekday()], "done": d in logged, "today": d == today}
            for d in (today - timedelta(days=n) for n in range(13, -1, -1))
        ]
        context["done_today"] = today in logged
        return context

    def post(self, request):
        """Log today's practice, or take it back."""
        from reminders_prototype.schedule import user_timezone

        from .models import PracticeDay

        today = timezone.now().astimezone(user_timezone(request.user)).date()
        if request.POST.get("action") == "undo":
            PracticeDay.objects.filter(user=request.user, day=today).delete()
            messages.success(request, "Today's practice is no longer logged.")
        else:
            PracticeDay.objects.get_or_create(user=request.user, day=today)
            messages.success(request, "Practice logged. Today's practice reminder will stay quiet.")
        return redirect("practice")


class ReminderClockView(LoginRequiredMixin, MVPTemplateView):
    """The demo's stand-in for cron: what is scheduled, and a button to play any moment."""

    template_name = "demo/reminder_clock.html"
    page_title = "Reminder clock"
    page_lead = (
        "A real project runs send_due_reminders once a minute. The demo's dev server does "
        "too. Here you can see what is scheduled and play any moment to see what it sends."
    )

    def get_context_data(self, **kwargs):
        """Every reminder that is on, for every account, with when it next comes."""
        import os

        from reminders_prototype.kinds import get_reminder_type
        from reminders_prototype.models import Reminder
        from reminders_prototype.schedule import describe_slots, humanise_moment, upcoming, user_timezone

        context = super().get_context_data(**kwargs)
        now = timezone.now()
        rows = []
        for reminder in Reminder.objects.filter(enabled=True).select_related("user").prefetch_related("slots"):
            kind = get_reminder_type(reminder.kind)
            if kind is None:
                continue
            tz = user_timezone(reminder.user)
            nxt = upcoming(list(reminder.slots.all()), tz, now, 1)
            rows.append(
                {
                    "user": reminder.user,
                    "name": kind.name,
                    "tz": tz.key,
                    "summary": describe_slots(list(reminder.slots.all())),
                    "next": humanise_moment(nxt[0][0], now, tz) if nxt else "",
                    "next_at": nxt[0][0] if nxt else None,
                }
            )
        rows.sort(key=lambda r: (r["next_at"] is None, r["next_at"] or now))
        context["rows"] = rows
        context["ticking"] = bool(os.environ.get("DEMO_REMINDER_TICKER"))
        context["now_local"] = timezone.localtime(now).strftime("%Y-%m-%dT%H:%M")
        return context

    def post(self, request):
        """Send what is due now, or play back one moment in the viewer's timezone."""
        from datetime import datetime, timedelta

        from reminders_prototype.delivery import send_due

        if request.POST.get("action") == "play":
            try:
                moment = timezone.make_aware(datetime.fromisoformat(request.POST["moment"]))
            except (KeyError, ValueError):
                messages.error(request, "Choose a date and time to play.")
                return redirect("reminder_clock")
            results = send_due(now=moment, since=moment - timedelta(minutes=1))
        else:
            results = send_due()
        if not results:
            messages.info(request, "Nothing was due.")
        for reminder, moment, outcome in results:
            messages.success(
                request,
                f"{reminder.user}: {get_reminder_name(reminder.kind)} — {outcome.replace('_', ' ')}.",
            )
        return redirect("reminder_clock")


def get_reminder_name(key):
    """A reminder type's name."""
    from reminders_prototype.kinds import get_reminder_type

    kind = get_reminder_type(key)
    return kind.name if kind else key
