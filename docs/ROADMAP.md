# Roadmap — django-mvp-community

**Date:** 2026-11-04

This document was designed against [GOALS.md](../GOALS.md). See also [CONTEXT.md](../CONTEXT.md)
for domain terminology and [CONSTITUTION.md](../CONSTITUTION.md) for project standards.

## Versioning

Releases are gated on goal importance, not on a count of features.

| Version | Gate |
|---|---|
| `0.0.x` | Building toward the Essential goals. Pre-viable, expect churn, nothing published |
| `0.1.0` | All Essential goals delivered. The minimum usable release, and the first publish |
| `0.1.x` → `0.x` | Advancing the Expected goals, at whatever granularity the work takes |
| `1.0.0` | All Expected goals delivered. The complete, dependable release |
| `1.x` | Stable line: fixes and additive features only |
| `2.0` | The next major, where breaking changes go |

A goal is not one minor: some take several releases, and one release can move two. Once `1.0`
ships, a breaking change never goes out as `1.x` — it waits for the next major.

*Aspirational goals may be developed against v2 or v1 as required.*

## Essential goals: v0.1.0

Everything needed to reach a minimum usable release.

### R1 — Features install one at a time

*delivered in [#5](https://github.com/django-mvp/django-mvp-community/issues/5) · advances G2, G3*

The base install depends on Django and django-mvp alone, and code that imports an extra's
packages lives only in `mvp_community.integrations.<extra>`. A test imports every other module
with each extra's packages blocked, so a module that reaches for one fails the suite even where
the extra is installed. The README covers installing an extra and overriding any template by
name. Each extra's packages, pages and URLs arrive with the item that builds its feature.

Serves G2 and G3.

### R2 — Email that looks like the application

*delivered in [#18](https://github.com/django-mvp/django-mvp-community/issues/18) · advances G4*

Notifications, digests and reminders all reach people by email, so branded, translated email is
the base the notification items build on. The look is django-mvp's own email layout, so the
project's other mail and this package's mail look the same. The queue, the log and the stored,
translated templates are django-post-office's, delivered through django-anymail.

**Deliverables:**
- Email the host project sends through the mail extra is queued and logged, then delivered through
  the project's provider.
- Stored email templates extend django-mvp's email layout and carry the project's look, and are
  sent in the recipient's language.
- Email templates can be edited and translated per language without a code change.
- Staff can see what was sent, to whom, and whether it was handed to the provider.

Serves G4. Out of scope: choosing or running a mail provider, and campaign or newsletter tools.

### R3 — Notifications on the site

*delivered in [#7](https://github.com/django-mvp/django-mvp-community/issues/7) · advances G1, G3*

The bell, the unread count and the notifications page are the package's first reason to exist.
A person sees what happened, marks it read, and chooses which kinds of notification they want.

**Deliverables:**
- A bell in the application shell showing the person's unread count, kept current without a page
  reload.
- A notifications page listing a person's notifications, newest first, with read and unread
  states and a way to mark all read.
- A notification preferences page in the Account Center where a person turns each notification
  type and channel on or off.
- Every page and component above can be replaced by overriding one template.

Serves G1 and G3. Out of scope: deciding when a notification is sent, which belongs to the host
project.

### R4 — Notifications by email, and digests

*delivered in [#23](https://github.com/django-mvp/django-mvp-community/issues/23) · advances G1, G4*

Joins the two previous items: a notification a person chose to receive by email arrives as
email, and someone who prefers fewer emails gets a daily or weekly digest instead.

**Deliverables:**
- Email as a notification channel, honouring each person's preferences.
- A daily and a weekly digest a person can choose instead of one email per notification.
- Digest and notification emails carry a one-click unsubscribe link, delivered here and not from R2.

Serves G1 and G4. Out of scope: push and reminders.

## Expected goals: v1.0.0

What a complete, dependable version is expected to have.

### R5 — Web push

*delivered in [#28](https://github.com/django-mvp/django-mvp-community/issues/28), [#34](https://github.com/django-mvp/django-mvp-community/issues/34), [#35](https://github.com/django-mvp/django-mvp-community/issues/35) · advances G5*

Notifications reach a person's browser or installed web app as push, through the same
preferences. Includes the subscribe and unsubscribe controls, and the explanation people need
before a phone will accept push from a web app.

### R6 — Reminders on a person's own schedule

*feature · advances G6*

A person chooses when to be reminded, such as weekdays at 7pm, and the reminder arrives then in
their timezone, through the channels they chose. Needs R3 to R5.

### R7 — Activity feeds and following

*delivered in [#12](https://github.com/django-mvp/django-mvp-community/issues/12) · advances G7*

A project shows what happened as a feed, and a person follows other people and objects to see
their activity. Includes the follow control, the feed component and a "following" page in the
Account Center.

## Aspirational goals: v2.0

Genuine wants whose absence never makes the package incomplete.

### R8 — Share images for shared links

*feature · advances G8*

A link to a page shows a generated preview image of that page when shared, made in the
background and kept until the page changes.

### R9 — Comments

*feature · advances G9*

People comment on any page or object, with replies, reporting and reactions. Waits until the
package it would build on has a stable release line.

### R10 — Badges

*delivered in [#93](https://github.com/django-mvp/django-mvp-community/issues/93) · advances G10*

People earn badges for what they do in a project. A badge has tiers, such as 1, 10 and 100
posts, and each person sees how far they are toward the next tier. No maintained Django package
provides this, so it is an app of its own, `mvp_community.contrib.badges`, with its own models
and migrations. A project that does not add it to `INSTALLED_APPS` gets no tables.

**Deliverables:**
- A project defines badges in code, in an app's `badges.py`, or staff define them in the admin
  and award them by hand.
- Each badge has one measure, checked against the thresholds of its tiers.
- Checks run when the project asks for one, when a watched model is saved or deleted, and from a
  scheduled command that fills in awards missed in the past, takes away awards that no longer
  apply when a badge says it may, and repairs the stored counts.
- A person's own badges page in the Account Center.
- A page listing every badge.
- When the notifications and activity extras are installed, earning a badge sends a notification
  and adds an activity entry.

Serves G10. Out of scope: points, levels, leaderboards, streaks and Open Badges export.
