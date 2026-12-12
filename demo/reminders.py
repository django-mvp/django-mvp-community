"""The demo's reminders: three reminder types, so every state of the pages can be seen.

A reminder is a notification type with a ``reminder`` attribute, registered like any
other. Practice shows the option to stay quiet on days the person already practised.
"""

from datetime import time

from django.urls import reverse
from generic_notifications.frequencies import RealtimeFrequency
from generic_notifications.types import NotificationType, register

from mvp_community.integrations.push.actions import LinkAction
from reminders_prototype.kinds import EVERY_DAY, WEEKDAYS, ReminderSpec


def practised_on(user, day):
    """Whether the person logged a practice on that date."""
    return user.practice_days.filter(day=day).exists()


def later(key):
    """The push button that opens Remind me later for a reminder type."""
    return LinkAction("Later", lambda notification: reverse("reminders:later", args=[key]))


@register
class PracticeReminder(NotificationType):
    """A nudge to practise, quiet on days the person already did."""

    key = "practice_reminder"
    name = "Practice"
    description = "A nudge to do your practice"
    realtime_only = True
    default_frequency = RealtimeFrequency
    reminder = ReminderSpec(
        subject="Time to practise",
        text="Ten minutes now keeps your week on track.",
        url="/practice/",
        default_days=WEEKDAYS,
        default_time=time(19, 0),
        done_on=practised_on,
        done_label="Not on days you've already practised",
        icon="practice",
    )
    push_actions = [LinkAction("Start practising", "/practice/"), later("practice_reminder")]


@register
class CheckInReminder(NotificationType):
    """An evening prompt to note how the day went."""

    key = "check_in_reminder"
    name = "Evening check-in"
    description = "A moment to note how your day went"
    realtime_only = True
    default_frequency = RealtimeFrequency
    reminder = ReminderSpec(
        subject="How was today?",
        text="Take a minute to note how your day went.",
        url="/",
        default_days=EVERY_DAY,
        default_time=time(21, 0),
        icon="check_in",
    )
    push_actions = [LinkAction("Check in", "/"), later("check_in_reminder")]


@register
class WeeklyReviewReminder(NotificationType):
    """A weekly prompt to look back and plan."""

    key = "weekly_review_reminder"
    name = "Weekly review"
    description = "Look back over your week and plan the next"
    realtime_only = True
    default_frequency = RealtimeFrequency
    reminder = ReminderSpec(
        subject="Your weekly review",
        text="Look back over the week and plan the next one.",
        url="/",
        default_days=(6,),
        default_time=time(18, 0),
        icon="weekly",
    )
    push_actions = [later("weekly_review_reminder")]
