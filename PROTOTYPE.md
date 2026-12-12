# Prototype: reminders on a person's own schedule

Branch `prototype-reminders`. Never merged: it is the reference the rebuild reads.
Roadmap item R6, goal G6.

Seed: `python manage.py seed_reminders_prototype` (after `seed_demo`).
`regular.user@example.com` has three weeks of reminders; `regular.user2@example.com` has none
and keeps the site's default timezone. Both use the password `password`.
The dev server sends due reminders once a minute when `.devserver.env` sets
`DEMO_REMINDER_TICKER=1`.

## The feature

**One feature: a person chooses when the site reminds them, and how.** The project offers
reminder types; the person turns each on, picks days and times in their own timezone, and
picks the channels. Stories:

1. **A project offers a reminder.** A developer registers a notification type with a `reminder`
   attribute: what it says, a suggested schedule, an optional check for "already done today".
   It reaches people through the channels, push and email every notification already uses.
2. **A person sees and switches their reminders.** `/account/reminders/`: every type, its
   schedule in one line, when the next one comes, its channels, and a switch. Turning one on
   uses the suggested schedule.
3. **A person sets when a reminder comes.** `/account/reminders/<type>/`: rows of days and a
   time, as many rows as they want ("weekdays at 19:00", "weekends at 10:00"), with a live
   preview of the next four and any clock change among them.
4. **A person chooses how it reaches them.** Channel switches on the same page; a warning and
   a link when push is on but no browser receives it. "Send a test now".
5. **A reminder keeps quiet when it is not needed.** "Not on days you've already practised",
   for types that give a check.
6. **A person pauses every reminder** for a day, three days, a week or two, and resumes.
7. **A person snoozes a reminder.** The push's "Later" button and the page it opens:
   in 15 minutes, an hour, three hours.
8. **Reminders follow the person's timezone.** The line saying which, linking to django-mvp's
   timezone preference; an offer to take the device's timezone when it differs.
9. **A person sees what a reminder did lately**: sent, test, skipped because done, skipped
   while paused, missed.

Work that is not a feature:

- The notification preferences page leaves reminder types out and carries their choices as
  hidden fields, because `save_notification_preferences` deletes and rebuilds every channel
  choice the person has. The rebuild needs a proper fix (save only the rows shown).

## Screens ("The look")

| Screen | Address | State | Widths |
|---|---|---|---|
| Reminders list | `/account/reminders/` | regular.user: two on, one off | phone, desktop |
| Reminders list, paused | same, after Pause for 3 days | regular.user | phone, desktop |
| Reminders list, first visit | same | regular.user2, browser in another timezone | phone, desktop |
| One reminder | `/account/reminders/practice_reminder/` | regular.user | phone, desktop |
| One reminder, refused | same, a row with no day, Save | regular.user | desktop |
| Remind me later | `/reminders/practice_reminder/later/` | regular.user | phone, desktop |
| Account Center card | `/account/` | any | desktop |

Files that carry the look, all ported by the one feature:

| File | Lands in `main` |
|---|---|
| `mvp_community/templates/mvp_community/reminders/list.html` | same path |
| `mvp_community/templates/mvp_community/reminders/edit.html` | same path |
| `mvp_community/templates/mvp_community/reminders/slot.html` | a Cotton component, `reminders.slot` |
| `mvp_community/templates/mvp_community/reminders/preview.html` | same path (htmx partial) |
| `mvp_community/templates/mvp_community/reminders/later.html` | same path |
| `mvp_community/templates/cotton/mvp_community/reminders/row.html` | same path |
| `mvp_community/templates/cotton/mvp_community/reminders/timezone.html` | same path |
| `mvp_community/templates/cotton/mvp_community/reminders/card.html` | same path |
| `mvp_community/static/mvp_community/reminders/reminders.css` | classes for the day chips, slot rows, preview and log; move what django-mvp's stylesheet can draw onto utilities |

Components searched for and not found: a day-of-week picker (`cotton_components --text "day"`,
`"week"`), a time-of-day field (`"time"`). Everything else on the screens is an installed
component: card, list and list.row, form.toggle, form.select, join, alert, badge, button,
mvp.page.title, mvp.text, mvp.page.list.empty.

## Data model and Article XII

The prototype has its own models (`reminders_prototype/models.py`) so it runs without a broker.
The package may not have models. The rebuild maps them onto django-celery-beat, the package
`docs/developer/brainstorm.md` already names:

| Prototype | Rebuild |
|---|---|
| `ReminderSlot` (days, time) | a `PeriodicTask` on a `CrontabSchedule` with `day_of_week`, `hour`, `minute` and the person's `timezone`, kwargs naming the person and type |
| `Reminder.enabled` | `PeriodicTask.enabled` on each of its tasks |
| `Reminder.skip_when_done` | the task's kwargs |
| `Reminder.snoozed_to` | a one-off `PeriodicTask` on a `ClockedSchedule` |
| `ReminderSettings.paused_until` | each task's `start_time`, or the task checking the pause |
| `ReminderLog` | django-generic-notifications' own `Notification` rows for sent ones; skipped and missed are not kept unless the spec decides they must be |
| the timezone | django-mvp's `locale` preference, as the prototype already uses. Changing it rewrites the person's crontabs |

The "missed if more than an hour late" rule, the clock-change rule (a time the clocks skip
comes after the gap; a time that happens twice comes the first time) and the "already done"
check live in the task the schedules call.

## Sam's decisions and design rules

(none yet)

## Decided on my own

- Reminder types are notification types, so channels, push buttons and email come for free,
  and a reminder's channel choice is the same row the preferences table stores.
- Reminders get their own page; their rows leave the notification preferences table.
- Several rows of days + time, instead of one set of days and several times, so weekdays and
  weekends can differ.
- Reminder email is always sent as it happens, never in a digest.
- A reminder more than an hour late is recorded as missed, not sent.
- Types come from the project. People can't write their own reminder text.
- Snooze offers 15 minutes, an hour or three hours; the usual schedule carries on.
- "Already done" defaults to on where a type offers it.

## Faked or skipped

- The models, the minute ticker in the dev server process and the demo's "Reminder clock"
  page: the rebuild uses django-celery-beat and the project's own beat process.
- The "Later" page changes state on a plain form post with no confirmation beyond the button;
  fine as built, but the push button opens it, so the spec should say the GET never changes
  anything.
- Day chips are checkboxes labelled with the full day name; checked against keyboard use only.
- Text is not marked for translation.
- The preferences page workaround above.

## What it replaces

Nothing on `main`: reminders don't exist yet. The demo's `AppointmentReminder` notification
type is an event reminder sent by the project, not a scheduled one, and stays as it is.
