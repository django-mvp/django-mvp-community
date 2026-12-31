# Changelog

All notable changes to this project are documented here.

The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

<!--
  Everything not yet released goes under [Unreleased], grouped by change type:
  Added, Changed, Deprecated, Removed, Fixed, Security. Prepare Release promotes
  that section to a version heading and dates it.

  Do NOT write a version heading by hand. Tag Release fires on any push to main
  that touches pyproject.toml, and the only thing stopping it cutting a release
  from that push is the absence of a `## [X.Y.Z]` section matching the version
  in pyproject.toml. Writing one here defeats that guard, and the repository
  ends up with a tag and a GitHub Release for a version nobody prepared.

  Write for someone deciding whether to upgrade. Say what changed for them and
  what they have to do about it, not which files moved.
-->

## [Unreleased]

<!-- scriv-insert-here -->

## [v0.3.0] - 2026-12-31

### Changed

- The package's rules now allow models and migrations in a feature that no maintained package provides. Such a feature is its own Django app under `mvp_community.contrib`, which a project adds to `INSTALLED_APPS` separately, so a project that does not use it gets no tables. The notification, mail and activity features still add none.
- Badges are added to the goals and the roadmap.

### Fixed

- Push notifications are sent again in a project whose user model has a UUID primary key. Building the push's Mark as read link failed for those users, so every push but the one sent when push is turned on was dropped.

## [v0.2.3] - 2026-12-28

### Changed

- The lock file, used for development and CI, moves to django-mvp 0.52.1 and django-cotton 2.10.0

- A draft pull request, and one that changes only documentation or a release, no longer runs the test suite. A change to the code or its configuration still does. A failure of the tests on `main` opens an issue, and a lock file conflict between `main` and an open pull request is resolved automatically.

- django-mvp 0.54 is allowed.

## [v0.2.2] - 2026-12-14

### Changed

- django-mvp 0.52 is allowed.

## [v0.2.1] - 2026-12-13

### Changed

- Requires django-mvp 0.51 (`>=0.51.0,<0.52`). Update django-mvp together with this package.

## [v0.2.0] - 2026-12-11

### Added

- A notification type can give each push a large image, by overriding `get_push_image(self, notification)` to return a static path, a URL or `None`. A type that does not sends its push as before.
- A notification type can put up to two buttons on its push, with `push_actions` or `get_push_actions(self, notification)`: `OPEN`, `MARK_READ`, which marks the notification read without opening the site, and `LinkAction(title, url)`. Each push also carries a tag so a repeat replaces the earlier one. Django's system checks warn about a type naming more than two buttons and a link button whose address has a host.
- A notification type can declare `realtime_only = True` to send its email at once, whatever frequency a person stored before. The preferences page shows "Email · Always as it happens" for it, and for every type with a required channel, where it offered no choice and did not say why.
- The demo has a Push previews page that draws each type's push on Windows, Android, macOS and iPhone from the payload the site sends.

### Changed

- Upgrading projects register the new icon `notifications.realtime` in `EASY_ICONS`, as the other notification icons are, for example `"notifications.realtime": "bi bi-lightning-charge"`. The preferences page draws it with the mail extra, and Django's system check `mvp_community.W003` warns when it is missing.
- A project that overrides the push service worker template adds the image, the buttons, the tag and the read address to its own, as the push guide describes. The package's worker handles all four.

- Requires django-mvp 0.50 (`>=0.50.0,<0.51`). Update django-mvp together with this package.

## [v0.1.10] - 2026-12-10

## [v0.1.9] - 2026-12-09

### Changed

- Requires django-mvp 0.47 (`>=0.47.0,<0.48`). Update django-mvp together with this package.
- The Notifications and Following cards on the Account Center landing page are links as a whole: a click anywhere on a card opens its page, and the cards no longer draw a "Manage notifications" or "Manage following" button. A project that replaced either card by shipping a component of the same name is unaffected.

### Fixed

- The Notifications and Following entries in the Account Center sidebar sit under a heading of their own, "Community". They used to be added with no heading, so they were drawn under whichever heading another app had added before them.

## [v0.1.8] - 2026-12-06

## [v0.1.7] - 2026-12-02

## [v0.1.6] - 2026-12-02

### Changed

- Requires django-mvp 0.42 and below 0.43, up from 0.41.

## [v0.1.5] - 2026-11-29

### Changed

- Requires django-mvp 0.41, up from 0.28.1, and below 0.42. Its pages and Account Center cards are drawn with django-mvp's new `<c-card>` and its header, body and footer parts, as `<c-mvp.card>` is gone. A project upgrading adds `"mvp_layout"` to `INSTALLED_APPS`, below `"daisy_cotton"`, as django-mvp 0.41 asks. A project that overrides one of this package's templates and copied a `<c-mvp.card>` from it must change it the same way.

## [v0.1.4] - 2026-11-09

### Fixed

- Opening a notification that no longer exists goes to the notifications page instead of "Page not
  found". A push links to its notification for as long as it stays on the person's device, so a
  project that deletes notifications, for example a reminder once the appointment has passed, left
  every push already sent pointing at a 404. A link to someone else's notification gets the same
  redirect and is still not marked read, so the address never says whether it exists. Nothing to
  change on upgrade.

## [v0.1.3] - 2026-11-09

### Fixed

- The notification preferences page and the following page sit under the Account Center's address.
  Both say in their breadcrumbs that they are in the Account Center, which django-mvp's URLs mount at
  `account/`, but they were served from `account-center/notifications/` and
  `account-center/following/`. They are now at `account/notifications/` and `account/following/`.
  Their URL names, `mvp_community_notifications:preferences` and `mvp_community_activity:following`,
  are unchanged, so links built with `{% url %}` or `reverse()` follow them. A link or bookmark
  written as the old address no longer resolves; point it at the new one.

## [v0.1.2] - 2026-11-09

### Fixed

- The notification preferences page fits a phone. With the site, email and push channels registered,
  the choice of how often email arrives widened the first column until the last channel's toggles
  sat off the edge of the card, so a person had to scroll sideways to reach them. That choice now
  sits on a line of its own under each type, spanning the table, and the channel columns are
  narrower, so every toggle is in reach at 360 pixels wide. A project that overrides
  `mvp_community/notifications/preferences.html` keeps its own layout.

## [v0.1.1] - 2026-11-09

### Fixed

- Notification email and digests are sent in a project whose user model has a UUID primary key.
  Building the unsubscribe link failed there, because the key was signed as a JSON value, so no
  notification email went out. The key is now signed as text. Links in email already sent keep
  working.
- An unsubscribe link whose signed key the user model cannot hold now opens the invalid-link page
  instead of failing with a server error.

## [v0.1.0] - 2026-11-09

### Added

- The package, generated and not yet doing anything.
- The `notifications` extra: a bell in the header showing the signed-in
  person's unread count, a notifications page with "Mark all read", and a
  notification preferences page in the Account Center, all built on
  django-generic-notifications. Install it with
  `pip install "django-mvp-community[notifications]"`.
- Notifications by email, with the `mail` extra installed: a person who chose
  email for a type receives it in django-mvp's email layout, written in the
  site's language (`NotificationEmailChannel.recipient_language` changes that),
  and a weekly digest beside the daily one. Name `NotificationEmailChannel` in
  a type's channels instead of django-generic-notifications' `EmailChannel`;
  system check `mvp_community.E001` reports any type that does not.
- Unsubscribing from notification email: every notification email and digest
  carries a link, and the `List-Unsubscribe` one-click header, that opens a page
  to turn email off for the types in that email. It works without signing in
  and does not expire. Types the project always sends by email carry no link.
- The `activity` extra, built on django-activity-stream: `ActivityFeedView`,
  a feed of the whole site or of one object that you mount at an address of
  your choosing, a following page in the Account Center, and components for
  recent activity, a follow control and a followers list. Install it with
  `pip install "django-mvp-community[activity]"`.
- The `mail` extra, built on django-post-office and django-anymail: every email
  your project sends is queued, logged with its full body and delivered through
  your provider, and stored templates extend django-mvp's email layout with a
  translation per language. It adds no code of its own; the new Mail page
  documents the settings. Install it with
  `pip install "django-mvp-community[mail]"`.
- The `push` extra, built on django-push-notifications and py-vapid: a person
  can get their notifications as push messages in their browser, even when the
  site is closed. The notification preferences page gains a push card that
  turns push on for the browser in use, lists the browsers receiving push and
  stops them one at a time, and `PushChannel` sends a push to each of them. Name
  `PushChannel` in a type's channels and set `WP_PRIVATE_KEY` and `WP_CLAIMS`.
  Install it with `pip install "django-mvp-community[push]"`.

### Changed

- Notification preferences no longer list django-generic-notifications'
  "System Message" type, and without the `mail` extra installed the email
  column is not drawn. Register your own type if you want a system message.
