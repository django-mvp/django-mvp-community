"""Seed the reminders prototype: weeks of history for regular.user, nothing for regular.user2."""

import random
from datetime import time, timedelta
from zoneinfo import ZoneInfo

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError
from django.utils import timezone
from generic_notifications.models import Notification, NotificationChannel
from generic_notifications.registry import registry

from demo.models import PracticeDay
from reminders_prototype.kinds import get_reminder_type
from reminders_prototype.models import Reminder, ReminderLog, ReminderSettings, ReminderSlot
from reminders_prototype.schedule import occurrences

BERLIN = ZoneInfo("Europe/Berlin")


class Command(BaseCommand):
    """Create the two prototype accounts and their reminders."""

    help = "Seed the reminders prototype."

    def handle(self, *args, **options):
        """Reset both accounts' reminders, then give regular.user three weeks of them."""
        if not settings.DEBUG:
            raise CommandError("Seeds known passwords; runs with DEBUG on only.")
        users = get_user_model()
        rng = random.Random(6)
        now = timezone.now()

        regular, _ = users.objects.get_or_create(username="regular.user@example.com", defaults={"email": "regular.user@example.com"})
        empty, _ = users.objects.get_or_create(username="regular.user2@example.com", defaults={"email": "regular.user2@example.com"})
        for user in (regular, empty):
            user.set_password("password")
            user.save()
            Reminder.objects.filter(user=user).delete()
            ReminderSettings.objects.filter(user=user).delete()
            PracticeDay.objects.filter(user=user).delete()
            Notification.objects.filter(recipient=user, notification_type__endswith="_reminder").delete()

        # regular.user2 keeps the site's default timezone, so the device check shows.
        empty.preferences = {}
        empty.save()
        regular.preferences.change("locale", timezone=BERLIN)
        regular.preferences.save()

        practice = Reminder.objects.create(user=regular, kind="practice_reminder", skip_when_done=True)
        ReminderSlot.objects.create(reminder=practice, days=[0, 1, 2, 3, 4], time=time(19, 0))
        ReminderSlot.objects.create(reminder=practice, days=[5, 6], time=time(10, 0))
        check_in = Reminder.objects.create(user=regular, kind="check_in_reminder")
        ReminderSlot.objects.create(reminder=check_in, days=list(range(7)), time=time(21, 30))
        weekly = Reminder.objects.create(user=regular, kind="weekly_review_reminder", enabled=False)
        ReminderSlot.objects.create(reminder=weekly, days=[6], time=time(18, 0))

        push = registry.get_channel("push")
        registry.get_type("practice_reminder").enable_channel(user=regular, channel=push)

        today = now.astimezone(BERLIN).date()
        for back in range(1, 22):
            if rng.random() < 0.55:
                PracticeDay.objects.create(user=regular, day=today - timedelta(days=back))

        pause_from = now - timedelta(days=10)
        pause_to = now - timedelta(days=8)
        start = now - timedelta(days=21)
        for reminder in (practice, check_in):
            kind = get_reminder_type(reminder.kind)
            for moment, slot, shifted in occurrences(list(reminder.slots.all()), BERLIN, start, now):
                day = moment.astimezone(BERLIN).date()
                if pause_from <= moment < pause_to:
                    outcome = ReminderLog.PAUSED
                elif reminder is practice and kind.reminder.done_on(regular, day):
                    outcome = ReminderLog.SKIPPED_DONE
                elif (now - moment).days == 13 and reminder is check_in:
                    outcome = ReminderLog.MISSED
                else:
                    outcome = ReminderLog.SENT
                channels = ["website", "push"] if reminder is practice else ["website", "email"]
                ReminderLog.objects.create(
                    reminder=reminder, due=moment, outcome=outcome,
                    channels=channels if outcome == ReminderLog.SENT else [],
                )
                if outcome == ReminderLog.SENT and now - moment < timedelta(days=3):
                    notification = Notification.objects.create(
                        recipient=regular,
                        notification_type=reminder.kind,
                        subject=kind.reminder.subject,
                        text=kind.reminder.text,
                        url=kind.reminder.url,
                        metadata={"reminder": reminder.pk},
                        read=None if now - moment < timedelta(hours=20) else now,
                    )
                    Notification.objects.filter(pk=notification.pk).update(added=moment)
                    NotificationChannel.objects.create(notification=notification, channel="website", sent_at=moment)
            reminder.checked_through = now
            reminder.save()
        self.stdout.write(self.style.SUCCESS("Seeded regular.user (three weeks) and regular.user2 (nothing)."))
