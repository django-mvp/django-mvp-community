"""Sending reminders when they are due.

``send_due`` runs once a minute (cron, Celery beat, or the dev server's ticker). Each
reminder remembers how far it has been checked, so a minute is never sent twice and a
server that was down catches up, except that a reminder more than an hour late is
recorded as missed rather than sent: a 19:00 nudge at 23:40 is noise.
"""

from datetime import timedelta

from django.utils import timezone
from generic_notifications import send_notification

from .kinds import get_reminder_type
from .models import Reminder, ReminderLog, ReminderSettings
from .schedule import occurrences, user_timezone

LATE_LIMIT = timedelta(hours=1)


def channels_for(notification_type, user):
    """The keys of the channels this reminder reaches the person on."""
    return [c.key for c in notification_type.get_enabled_channels(user)]


def deliver(reminder, due, outcome=ReminderLog.SENT):
    """Send one reminder now, and record it."""
    notification_type = get_reminder_type(reminder.kind)
    spec = notification_type.reminder
    send_notification(
        recipient=reminder.user,
        notification_type=notification_type,
        subject=spec.subject,
        text=spec.text,
        url=spec.url,
        metadata={"reminder": reminder.pk, "due": due.isoformat()},
    )
    return ReminderLog.objects.create(
        reminder=reminder,
        due=due,
        outcome=outcome,
        channels=channels_for(notification_type, reminder.user),
    )


def is_paused(user, moment):
    """Whether the person paused all reminders over this moment."""
    settings = ReminderSettings.objects.filter(user=user).first()
    return bool(settings and settings.paused_until and moment < settings.paused_until)


def send_due(now=None, since=None):
    """Send every reminder due up to now. Returns what happened, for the demo's clock page.

    ``since`` checks a window ending at ``now`` without moving any reminder's
    bookmark, which is how the clock page plays a moment back.
    """
    now = now or timezone.now()
    results = []
    reminders = Reminder.objects.filter(enabled=True).select_related("user")
    for reminder in reminders:
        notification_type = get_reminder_type(reminder.kind)
        if notification_type is None:
            continue
        spec = notification_type.reminder
        tz = user_timezone(reminder.user)
        start = since or reminder.checked_through or (now - timedelta(minutes=1))
        for moment, slot, shifted in occurrences(list(reminder.slots.all()), tz, start, now):
            local_day = moment.astimezone(tz).date()
            if now - moment > LATE_LIMIT:
                outcome = ReminderLog.MISSED
            elif is_paused(reminder.user, moment):
                outcome = ReminderLog.PAUSED
            elif reminder.skip_when_done and spec.done_on and spec.done_on(reminder.user, local_day):
                outcome = ReminderLog.SKIPPED_DONE
            else:
                deliver(reminder, moment)
                results.append((reminder, moment, ReminderLog.SENT))
                continue
            ReminderLog.objects.create(reminder=reminder, due=moment, outcome=outcome)
            results.append((reminder, moment, outcome))
        if reminder.snoozed_to and start < reminder.snoozed_to <= now:
            deliver(reminder, reminder.snoozed_to, ReminderLog.SNOOZED)
            results.append((reminder, reminder.snoozed_to, ReminderLog.SNOOZED))
            reminder.snoozed_to = None
        if since is None:
            reminder.checked_through = now
        reminder.save(update_fields=["checked_through", "snoozed_to"])
    return results
