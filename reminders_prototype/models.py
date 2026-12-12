"""What a person chose for each reminder the site offers.

The real build keeps none of these: a slot is a django-celery-beat PeriodicTask on a
CrontabSchedule carrying the person's timezone. They exist so the prototype runs
without a broker.
"""

from django.conf import settings
from django.db import models


class ReminderSettings(models.Model):
    """Settings across all of a person's reminders: a pause."""

    user = models.OneToOneField(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="reminder_settings"
    )
    paused_until = models.DateTimeField(null=True, blank=True)


class Reminder(models.Model):
    """One reminder type, as one person set it up."""

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="reminders"
    )
    kind = models.CharField(max_length=50)
    enabled = models.BooleanField(default=True)
    skip_when_done = models.BooleanField(default=True)
    snoozed_to = models.DateTimeField(null=True, blank=True)
    checked_through = models.DateTimeField(null=True, blank=True)
    created = models.DateTimeField(auto_now_add=True)
    updated = models.DateTimeField(auto_now=True)

    class Meta:
        unique_together = [("user", "kind")]


class ReminderSlot(models.Model):
    """Days of the week and a time of day, in the person's timezone."""

    reminder = models.ForeignKey(Reminder, on_delete=models.CASCADE, related_name="slots")
    days = models.JSONField(default=list)  # 0 = Monday
    time = models.TimeField()

    class Meta:
        ordering = ["time", "id"]


class ReminderLog(models.Model):
    """What happened at one moment a reminder was due."""

    SENT = "sent"
    TEST = "test"
    SNOOZED = "snoozed"
    SKIPPED_DONE = "skipped_done"
    PAUSED = "paused"
    MISSED = "missed"
    OUTCOMES = [
        (SENT, "Sent"),
        (TEST, "Test"),
        (SNOOZED, "Sent after snoozing"),
        (SKIPPED_DONE, "Skipped, already done"),
        (PAUSED, "Skipped, paused"),
        (MISSED, "Missed"),
    ]

    reminder = models.ForeignKey(Reminder, on_delete=models.CASCADE, related_name="log")
    due = models.DateTimeField()
    outcome = models.CharField(max_length=20, choices=OUTCOMES)
    channels = models.JSONField(default=list)

    class Meta:
        ordering = ["-due"]
