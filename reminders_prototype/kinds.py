"""How a project offers a reminder: a notification type with a ``reminder`` attribute.

A reminder is a notification, so it reaches a person through the same channels and
the same push, bell and email as every other notification. The type says what the
reminder says and suggests a schedule; the person chooses the rest.
"""

from dataclasses import dataclass, field
from datetime import time
from typing import Callable

from generic_notifications.registry import registry

WEEKDAYS = (0, 1, 2, 3, 4)
EVERY_DAY = (0, 1, 2, 3, 4, 5, 6)
WEEKENDS = (5, 6)


@dataclass
class ReminderSpec:
    """What a reminder says, and the schedule it starts from."""

    subject: str
    text: str = ""
    url: str = ""
    default_days: tuple = WEEKDAYS
    default_time: time = time(19, 0)
    #: Returns True when the person already did the thing on that local date.
    done_on: Callable | None = None
    #: The option's label, shown only when ``done_on`` is given.
    done_label: str = ""
    icon: str = "reminders"
    extra: dict = field(default_factory=dict)


def reminder_types():
    """Every registered notification type that is a reminder, in registration order."""
    return [t for t in registry.get_all_types() if getattr(t, "reminder", None)]


def get_reminder_type(key):
    """The reminder type with this key, or None."""
    for t in reminder_types():
        if t.key == key:
            return t
    return None
