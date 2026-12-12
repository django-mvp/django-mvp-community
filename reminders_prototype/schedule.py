"""When a reminder is due, in the person's own timezone.

A slot is a wall-clock time on some days of the week. It is kept as the time and the
timezone's name, never converted to UTC ahead of time, so "19:00" stays 19:00 when the
clocks change or the person moves.
"""

from datetime import date, datetime, time, timedelta
from zoneinfo import ZoneInfo

from django.utils import timezone as dj_timezone

DAY_NAMES = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]
DAY_SHORT = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]
DAY_LETTER = ["M", "T", "W", "T", "F", "S", "S"]


def user_timezone(user):
    """The person's timezone from django-mvp's locale preference."""
    return ZoneInfo(str(user.preferences["locale"]["timezone"]))


def wall_clock(day: date, at: time, tz: ZoneInfo):
    """The moment a wall-clock time happens on a day, and whether the clocks moved it.

    A time that does not exist on that day, because the clocks went forward through
    it, is moved forward by the gap, as phones do. A time that happens twice, when the
    clocks go back, is the first of the two.
    """
    naive = datetime.combine(day, at)
    aware = naive.replace(tzinfo=tz, fold=0)
    real = aware.astimezone(ZoneInfo("UTC")).astimezone(tz)
    return real, real.replace(tzinfo=None) != naive


def describe_days(days):
    """Days of the week as people say them: every day, weekdays, Mon, Wed and Fri."""
    days = sorted(set(days))
    if days == list(range(7)):
        return "Every day"
    if days == [0, 1, 2, 3, 4]:
        return "Weekdays"
    if days == [5, 6]:
        return "Weekends"
    if not days:
        return "No days"
    if len(days) == 1:
        return DAY_NAMES[days[0]] + "s"
    # A run of three or more reads as a range.
    runs = [[days[0], days[0]]]
    for d in days[1:]:
        if d == runs[-1][1] + 1:
            runs[-1][1] = d
        else:
            runs.append([d, d])
    parts = []
    for first, last in runs:
        if last - first >= 2:
            parts.append(f"{DAY_SHORT[first]}–{DAY_SHORT[last]}")
        else:
            parts.extend(DAY_SHORT[d] for d in range(first, last + 1))
    if len(parts) == 1:
        return parts[0]
    return ", ".join(parts[:-1]) + " and " + parts[-1]


def describe_time(at: time):
    """A time the way the site writes times."""
    return at.strftime("%H:%M")


def describe_slots(slots):
    """One line for a reminder's whole schedule: Weekdays at 19:00 · Sat and Sun at 10:00."""
    # Slots that share their days read as one: Weekdays at 08:00 and 19:00.
    groups = {}
    for slot in slots:
        groups.setdefault(tuple(sorted(slot.days)), []).append(slot.time)
    parts = []
    for days, times in sorted(groups.items(), key=lambda item: (min(item[0] or (7,)), min(item[1]))):
        times = sorted(times)
        labels = [describe_time(t) for t in times]
        joined = labels[0] if len(labels) == 1 else ", ".join(labels[:-1]) + " and " + labels[-1]
        parts.append(f"{describe_days(days)} at {joined}")
    return " · ".join(parts)


def occurrences(slots, tz, start, end):
    """Every moment in (start, end] a slot is due, as (moment, slot, shifted), in order."""
    found = {}
    first = start.astimezone(tz).date() - timedelta(days=1)
    last = end.astimezone(tz).date() + timedelta(days=1)
    day = first
    while day <= last:
        for slot in slots:
            if day.weekday() in slot.days:
                moment, shifted = wall_clock(day, slot.time, tz)
                if start < moment <= end and moment not in found:
                    found[moment] = (moment, slot, shifted)
        day += timedelta(days=1)
    return [found[m] for m in sorted(found)]


def upcoming(slots, tz, now=None, count=3):
    """The next few moments a reminder is due, within the next five weeks."""
    now = now or dj_timezone.now()
    return occurrences(slots, tz, now, now + timedelta(days=35))[:count]


def clock_changes(tz, start, end):
    """Days between start and end on which the timezone's clocks change, with the change."""
    changes = []
    day = start.astimezone(tz).date()
    last = end.astimezone(tz).date()
    previous = datetime.combine(day, time(12), tz).utcoffset()
    while day < last:
        day += timedelta(days=1)
        offset = datetime.combine(day, time(12), tz).utcoffset()
        if offset != previous:
            changes.append((day, "forward" if offset > previous else "back"))
            previous = offset
    return changes


def humanise_moment(moment, now, tz):
    """Today at 19:00, Tomorrow at 07:30, Friday at 19:00, Mon 22 Dec at 19:00."""
    local = moment.astimezone(tz)
    today = now.astimezone(tz).date()
    at = local.strftime("%H:%M")
    delta = (local.date() - today).days
    if delta == 0:
        return f"Today at {at}"
    if delta == 1:
        return f"Tomorrow at {at}"
    if 1 < delta < 7:
        return f"{DAY_NAMES[local.weekday()]} at {at}"
    return f"{DAY_SHORT[local.weekday()]} {local.day} {local.strftime('%b')} at {at}"


def slot_order(slot):
    """Slots in the order people read a week: the earliest first day, then the time."""
    return (min(slot.days or [7]), slot.time or time(0))


def in_sentence(label):
    """A humanised moment placed mid-sentence: today, tomorrow, but Tuesday stays capitalised."""
    for word in ("Today", "Tomorrow"):
        if label.startswith(word):
            return word.lower() + label[len(word):]
    return label
