"""The reminders pages: the list, one reminder's schedule, its preview, and Later."""

from datetime import datetime, time, timedelta
from zoneinfo import ZoneInfo, available_timezones

from django.contrib import messages
from django.contrib.auth.mixins import LoginRequiredMixin
from django.http import Http404
from django.shortcuts import redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views import View
from generic_notifications.registry import registry
from mvp.views import MVPTemplateView

from .delivery import deliver
from .kinds import get_reminder_type, reminder_types
from .models import Reminder, ReminderLog, ReminderSettings, ReminderSlot
from .schedule import (
    DAY_LETTER,
    DAY_NAMES,
    DAY_SHORT,
    clock_changes,
    describe_slots,
    humanise_moment,
    upcoming,
    in_sentence,
    slot_order,
    user_timezone,
)

CHANNEL_LABELS = {"website": "On the site", "email": "Email", "push": "Push"}
CHANNEL_ICONS = {"website": "notifications", "email": "reminders.email", "push": "notifications.push"}
PAUSES = [(1, "For today"), (3, "For 3 days"), (7, "For a week"), (14, "For 2 weeks")]
LATER = [(15, "In 15 minutes"), (60, "In an hour"), (180, "In 3 hours")]


def channel_choices(notification_type, user):
    """Each channel the site has, and whether this reminder reaches the person on it."""
    enabled = {c.key for c in notification_type.get_enabled_channels(user)}
    required = {c.key for c in notification_type.required_channels}
    forbidden = {c.key for c in notification_type.forbidden_channels}
    return [
        {
            "key": c.key,
            "label": CHANNEL_LABELS.get(c.key, c.name),
            "icon": CHANNEL_ICONS.get(c.key, "notifications"),
            "enabled": c.key in enabled,
            "required": c.key in required,
        }
        for c in registry.get_all_channels()
        if c.key not in forbidden
    ]


def push_devices(user):
    """How many browsers receive the person's push."""
    try:
        from push_notifications.models import WebPushDevice
    except ImportError:
        return None
    return WebPushDevice.objects.filter(user=user, active=True).count()


def paused_until(user):
    """When the person's pause ends, or None."""
    settings = ReminderSettings.objects.filter(user=user).first()
    if settings and settings.paused_until and settings.paused_until > timezone.now():
        return settings.paused_until
    return None


def default_slots(spec):
    """The schedule a reminder starts from: the type's suggestion."""
    return [ReminderSlot(days=list(spec.default_days), time=spec.default_time)]


class ReminderListView(LoginRequiredMixin, MVPTemplateView):
    """Every reminder the site offers, and whether and when each reaches the person."""

    template_name = "mvp_community/reminders/list.html"
    page_title = "Reminders"
    page_lead = "Choose what the site reminds you about, and when."
    breadcrumbs = [{"text": "Account Center"}, {"text": "Reminders"}]

    def get_context_data(self, **kwargs):
        """The rows, the timezone, and the pause."""
        context = super().get_context_data(**kwargs)
        user = self.request.user
        tz = user_timezone(user)
        now = timezone.now()
        pause = paused_until(user)
        saved = {r.kind: r for r in Reminder.objects.filter(user=user).prefetch_related("slots")}
        rows = []
        for notification_type in reminder_types():
            reminder = saved.get(notification_type.key)
            on = bool(reminder and reminder.enabled)
            slots = sorted(reminder.slots.all(), key=slot_order) if reminder else default_slots(notification_type.reminder)
            next_moments = upcoming(slots, tz, now, 1) if on else []
            if on and pause:
                next_moments = [m for m in upcoming(slots, tz, pause, 1)]
            last = reminder.log.filter(outcome__in=[ReminderLog.SENT, ReminderLog.SNOOZED, ReminderLog.TEST]).first() if reminder else None
            rows.append(
                {
                    "type": notification_type,
                    "spec": notification_type.reminder,
                    "on": on,
                    "set_up": reminder is not None,
                    "summary": describe_slots(slots),
                    "next": humanise_moment(next_moments[0][0], now, tz) if next_moments else "",
                    "snoozed": in_sentence(humanise_moment(reminder.snoozed_to, now, tz)) if reminder and reminder.snoozed_to and reminder.snoozed_to > now else "",
                    "last": in_sentence(humanise_moment(last.due, now, tz)) if last else "",
                    "channels": [c for c in channel_choices(notification_type, user) if c["enabled"]],
                    "edit_url": reverse("reminders:edit", args=[notification_type.key]),
                }
            )
        context.update(
            rows=rows,
            tz_name=str(tz.key),
            tz_label=tz_label(tz, now),
            paused_until=in_sentence(humanise_moment(pause, now, tz).replace(" at 00:00", "")) if pause else "",
            pauses=PAUSES,
            preferences_url=reverse("account-preferences"),
            any_on=any(r["on"] for r in rows),
        )
        return context

    def post(self, request):
        """Turn a reminder on or off, pause or resume them all, or take the device's timezone."""
        action = request.POST.get("action")
        user = request.user
        if action == "toggle":
            notification_type = get_reminder_type(request.POST.get("kind", ""))
            if notification_type is None:
                raise Http404
            on = request.POST.get("enabled") == "on"
            reminder, created = Reminder.objects.get_or_create(user=user, kind=notification_type.key, defaults={"enabled": on})
            if created:
                for slot in default_slots(notification_type.reminder):
                    slot.reminder = reminder
                    slot.save()
            reminder.enabled = on
            reminder.checked_through = timezone.now()
            reminder.save()
            name = notification_type.name
            messages.success(request, f"{name} reminders are on." if on else f"{name} reminders are off.")
        elif action == "pause":
            days = int(request.POST.get("days", "1"))
            tz = user_timezone(user)
            today = timezone.now().astimezone(tz).date()
            until = datetime.combine(today + timedelta(days=days), time(0), tz)
            ReminderSettings.objects.update_or_create(user=user, defaults={"paused_until": until})
            messages.success(request, "Reminders are paused.")
        elif action == "resume":
            ReminderSettings.objects.filter(user=user).update(paused_until=None)
            messages.success(request, "Reminders are back on.")
        elif action == "timezone":
            name = request.POST.get("timezone", "")
            if name in available_timezones():
                user.preferences.change("locale", timezone=ZoneInfo(name))
                user.preferences.save()
                messages.success(request, f"Your reminders now follow {name.replace('_', ' ')} time.")
        return redirect("reminders:list")


def tz_label(tz, now):
    """Europe/Berlin (UTC+01:00)."""
    offset = now.astimezone(tz).strftime("%z")
    return f"{tz.key.replace('_', ' ')} (UTC{offset[:3]}:{offset[3:]})"


def read_slots(data):
    """The slots a submitted form describes, and an error for each that is incomplete."""
    slots, errors = [], {}
    indexes = sorted({int(k.split("-")[1]) for k in data if k.startswith("slot-") and k.split("-")[1].isdigit()})
    for i in indexes:
        days = sorted({int(d) for d in data.getlist(f"slot-{i}-days") if d.isdigit() and 0 <= int(d) <= 6})
        raw = data.get(f"slot-{i}-time", "")
        try:
            at = time.fromisoformat(raw) if raw else None
        except ValueError:
            at = None
        if f"slot-{i}-time" not in data and not days:
            continue
        if not days and at is None:
            continue
        if not days:
            errors[len(slots)] = "Choose at least one day."
        elif at is None:
            errors[len(slots)] = "Choose a time."
        slots.append(ReminderSlot(days=days, time=at or time(0)))
    return slots, errors


class ReminderEditView(LoginRequiredMixin, MVPTemplateView):
    """One reminder's schedule, the channels it uses, and what it has done lately."""

    template_name = "mvp_community/reminders/edit.html"

    def setup_type(self, key):
        """The reminder type for this address, or 404."""
        notification_type = get_reminder_type(key)
        if notification_type is None:
            raise Http404
        return notification_type

    def get(self, request, key):
        """Show the reminder, filled with the person's schedule or the type's suggestion."""
        notification_type = self.setup_type(key)
        reminder = Reminder.objects.filter(user=request.user, kind=key).first()
        slots = sorted(reminder.slots.all(), key=slot_order) if reminder else default_slots(notification_type.reminder)
        return self.render_page(notification_type, reminder, slots, {})

    def render_page(self, notification_type, reminder, slots, errors, status=200):
        """Render the page for a schedule, saved or just submitted."""
        user = self.request.user
        tz = user_timezone(user)
        now = timezone.now()
        log = list(reminder.log.all()[:8]) if reminder else []
        for entry in log:
            entry.when = humanise_moment(entry.due, now, tz)
            entry.channel_labels = ", ".join(CHANNEL_LABELS.get(c, c) for c in entry.channels)
        self.page_title = notification_type.name
        self.page_lead = notification_type.description
        self.breadcrumbs = [
            {"text": "Account Center"},
            {"text": "Reminders", "href": reverse("reminders:list")},
            {"text": notification_type.name},
        ]
        context = self.get_context_data(
            type=notification_type,
            spec=notification_type.reminder,
            reminder=reminder,
            on=bool(reminder and reminder.enabled),
            slots=[
                {"index": i, "days": s.days, "time": s.time.strftime("%H:%M") if s.time else "", "error": errors.get(i, "")}
                for i, s in enumerate(slots)
            ],
            next_index=len(slots),
            days=[{"value": i, "letter": DAY_LETTER[i], "short": DAY_SHORT[i], "name": DAY_NAMES[i]} for i in range(7)],
            channels=channel_choices(notification_type, user),
            push_devices=push_devices(user),
            push_settings_url=reverse("mvp_community_notifications:preferences") + "#push",
            tz_name=tz.key,
            tz_label=tz_label(tz, now),
            preferences_url=reverse("account-preferences"),
            preview=preview_context(slots, tz, now, paused_until(user)) if not errors else {"invalid": True},
            log=log,
            paused_until=paused_until(user),
            list_url=reverse("reminders:list"),
        )
        return self.render_to_response(context, status=status)

    def post(self, request, key):
        """Save the schedule and channels, turn the reminder off, or send a test."""
        notification_type = self.setup_type(key)
        user = request.user
        action = request.POST.get("action", "save")
        reminder = Reminder.objects.filter(user=user, kind=key).first()
        if action == "test":
            if reminder is None:
                reminder = Reminder.objects.create(user=user, kind=key, enabled=False)
            entry = deliver(reminder, timezone.now(), ReminderLog.TEST)
            where = ", ".join(CHANNEL_LABELS.get(c, c).lower() for c in entry.channels) or "nowhere: every channel is off"
            messages.success(request, f"A test reminder is on its way: {where}.")
            return redirect("reminders:edit", key=key)
        if action == "off":
            if reminder:
                reminder.enabled = False
                reminder.save()
            messages.success(request, f"{notification_type.name} reminders are off.")
            return redirect("reminders:list")
        slots, errors = read_slots(request.POST)
        if not slots:
            errors[0] = "Add at least one time."
            slots = [ReminderSlot(days=[], time=None)]
        if errors:
            return self.render_page(notification_type, reminder, slots, errors, status=400)
        if reminder is None:
            reminder = Reminder(user=user, kind=key)
        reminder.enabled = True
        reminder.skip_when_done = request.POST.get("skip_when_done") == "on"
        reminder.checked_through = timezone.now()
        reminder.save()
        reminder.slots.all().delete()
        for slot in slots:
            slot.reminder = reminder
            slot.save()
        for channel in channel_choices(notification_type, user):
            if channel["required"]:
                continue
            channel_class = registry.get_channel(channel["key"])
            if request.POST.get(f"channel-{channel['key']}") == "on":
                notification_type.enable_channel(user=user, channel=channel_class)
            else:
                notification_type.disable_channel(user=user, channel=channel_class)
        messages.success(request, f"{notification_type.name} reminders are saved: {describe_slots(slots).lower().replace('every day', 'every day')}.")
        return redirect("reminders:list")


def preview_context(slots, tz, now, pause):
    """The next few reminders a schedule gives, and any clock change among them."""
    start = max(now, pause) if pause else now
    moments = upcoming(slots, tz, start, 4)
    changes = clock_changes(tz, now, moments[-1][0]) if moments else []
    return {
        "moments": [
            {"label": humanise_moment(m, now, tz), "shifted": shifted, "asked": slot.time.strftime("%H:%M")}
            for m, slot, shifted in moments
        ],
        "changes": [
            {"label": "on " + in_sentence(humanise_moment(datetime.combine(day, time(12), tz), now, tz).replace(" at 12:00", "")), "direction": direction}
            for day, direction in changes
        ],
        "paused": in_sentence(humanise_moment(pause, now, tz).replace(" at 00:00", "")) if pause else "",
        "summary": describe_slots(slots) if slots else "",
    }


class ReminderPreviewView(LoginRequiredMixin, View):
    """The preview of a schedule being edited, redrawn as the person changes it."""

    def get(self, request, key):
        """Render the preview for the form's current values."""
        if get_reminder_type(key) is None:
            raise Http404
        slots, errors = read_slots(request.GET)
        tz = user_timezone(request.user)
        context = {"preview": {"invalid": True} if errors or not slots else preview_context(slots, tz, timezone.now(), paused_until(request.user))}
        return render(request, "mvp_community/reminders/preview.html", context)


class ReminderLaterView(LoginRequiredMixin, MVPTemplateView):
    """Remind me later: what a reminder's push button and email link open."""

    template_name = "mvp_community/reminders/later.html"
    page_title = "Remind me later"

    def get_context_data(self, **kwargs):
        """The reminder, and the choices of when."""
        context = super().get_context_data(**kwargs)
        notification_type = get_reminder_type(self.kwargs["key"])
        if notification_type is None:
            raise Http404
        tz = user_timezone(self.request.user)
        now = timezone.now()
        context.update(
            type=notification_type,
            spec=notification_type.reminder,
            choices=[(m, label, (now + timedelta(minutes=m)).astimezone(tz).strftime("%H:%M")) for m, label in LATER],
        )
        return context

    def post(self, request, key):
        """Snooze the reminder and say until when."""
        notification_type = get_reminder_type(key)
        if notification_type is None:
            raise Http404
        minutes = int(request.POST.get("minutes", "60"))
        reminder, _ = Reminder.objects.get_or_create(user=request.user, kind=key, defaults={"enabled": False})
        reminder.snoozed_to = timezone.now() + timedelta(minutes=minutes)
        reminder.save()
        tz = user_timezone(request.user)
        messages.success(request, f"We'll remind you again at {reminder.snoozed_to.astimezone(tz).strftime('%H:%M')}.")
        return redirect("reminders:list")
