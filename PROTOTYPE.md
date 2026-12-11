# Prototype: richer pushes and as-it-happens email

Branch `prototype-push-delivery`. A reference for the rebuild. It is never merged.

Record: https://github.com/django-mvp/django-mvp-community/issues/76

Covers three issues:

- [Show a large image in a push](https://github.com/django-mvp/django-mvp-community/issues/34)
- [Add action buttons to a push](https://github.com/django-mvp/django-mvp-community/issues/35)
- [Let a notification type send its email only as it happens](https://github.com/django-mvp/django-mvp-community/issues/46)

Seed: `python manage.py seed_push_prototype`. Set `DEMO_SITE_DOMAIN` to the address the demo is opened at, because a push's image and icon are absolute addresses built from the site's domain. `regular.user@example.com` has notifications of every type, with a daily digest stored for appointment reminders. `regular.user2@example.com` has nothing. The password for both is `password`.

## The features

None of the three is a new feature. Each adds a story to a feature that already has a specification: images and buttons to `specs/005-notifications-by-web-push`, the as-it-happens email to `specs/004-notifications-by-email`. All three land as one change, one pull request closing #34, #35 and #46: they share the service worker, the push channel and the demo, and the prototype measures 958 changed lines.

1. **Image in a push (#34).** A type gives a large image per notification by overriding `get_push_image(self, notification)`, which returns a static path, a URL or `None`. The channel sends it as an absolute address under `image`. A type without the method sends pushes as before.
2. **Buttons on a push (#35).** A type names its buttons in `push_actions`, or chooses them per notification by overriding `get_push_actions(self, notification)`. There are three kinds: `OPEN` opens the notification, `MARK_READ` marks it read without opening the site, and `LinkAction(title, url)` opens an address of its own (a string, or a callable that takes the notification) and marks the notification read. Only the first two are sent. The payload also carries a `tag`, so a repeated push replaces the earlier one, and a signed `read_url`.
3. **Email only as it happens (#46).** A type declares `realtime_only = True`. The preferences page then shows "Email · Always as it happens" where other types offer a choice of digest, and it fades when the person turns the email off. The email channel sends the type at once, whatever frequency is stored. A type with a required channel gets the same line, because its email was already always sent at once and the page never said so.

The demo's **Push previews** page (`/push-previews/`) stays in the demo. The demo is served over plain HTTP, where no browser can turn push on, so the page draws each type's push on Windows, Android, macOS and iPhone from the payload the channel really sends. Its buttons do what the service worker does.

## Screens

| Screen | Address | State | Widths |
|---|---|---|---|
| Push previews, signed in with history | `/push-previews/` | `regular.user` | 1280, 390 |
| Push previews, first visit | `/push-previews/` | `regular.user2`, every card a sample | 1280, 390 |
| Notification preferences | `/account/notifications/` | `regular.user`: the reminders and security rows show the as-it-happens line | 1280, 390 |

## The look

| File | What it carries | Ported by | Lands at |
|---|---|---|---|
| `mvp_community/templates/mvp_community/notifications/preferences.html` | The "Always as it happens" row: a join of an Email label and the bolt and text, fading with the toggle | #46 | Same path |
| `mvp_community/templates/mvp_community/push/worker.js` | Showing the image, the buttons and the tag. What each button does | #34 (image), #35 (buttons, tag, mark read) | Same path |
| `mvp_community/templates/cotton/mvp_community/notifications/bell.html` | Listens for the worker's message, so the bell refreshes after a push is marked read | #35 | Same path |
| `demo/templates/demo/push_preview.html` | The previews page and its drawn system chrome (CSS in the page's `<style>`) | #35 | `demo/templates/demo/` |
| `demo/static/demo/push/*.jpg`, `browser.svg` | Demo images at 4:3, 1440×1080, and a generic browser glyph | #34 | `demo/static/demo/push/` |

The icon `notifications.realtime` (`bi bi-lightning-charge`) is new. A project registers it in `EASY_ICONS` like the other notification icons, and the docs' icon table names it.

## Shared pieces

- **Static path or URL to an absolute address.** `PushChannel.icon` and `PushChannel.image` both do this (`channels.py`). The rebuild writes one helper and both use it.
- **"Is this type's email always immediate?"** `email_is_realtime_only` in `notifications/channels.py` is used by the channel and by `PreferencesView`. It stays one function.

## Duplication to remove

- In `push_preview.html`, the button markup is repeated for each of the three systems that draw buttons. One Cotton component in the demo draws them.
- The preview page's `press()` repeats what the worker does. That is acceptable for a demo aid, but the comment has to say so.

## Data model

No new models. The image comes from wherever the project keeps it: the demo puts it in `Notification.metadata["image"]`. No migrations.

## Rules this changes

The change rewrites two lines of the repository's own rules, approved with the split:

- README, *Scope & philosophy*: "A notification, mail or activity engine. It adds no logic or models of its own." becomes "It adds no models of its own, and no logic beyond delivering what those packages decide and letting people act on a notification where it was delivered."
- `CONSTITUTION.md`, Article XII: "This package presents the work of established packages and adds none of its own." gains "…except acting on a notification where it was delivered, such as marking it read from its push." Marking a notification read from a push needs a signed address that works without a session, and none of the packages this one builds on provides it.

## Agreed with the split

- The read address is authentication work under Article V, so the change gets a security review.
- A system check warns when a type names more than two buttons, and when a link button's address is off the site.
- The new `notifications.realtime` icon is also drawn for every type with a required channel, and an icon that is not registered raises an error. A system check warns when it is missing, and the changelog names it, so a project that upgrades registers it.

## Decided on my own

- **Image per notification, by method, not by attribute.** The issue asks for an image per notification, so `get_push_image(notification)` follows the library's own `get_subject`/`get_text` naming.
- **Three button kinds, two at most.** Chromium and Firefox draw two, so a third is dropped silently rather than raising an error. The rebuild should add a system check warning for a type that names more than two.
- **Mark as read works without a session.** The worker posts to `notifications/push/read/<token>/`. The token is signed, names the notification and its recipient, and lasts 30 days. The browser may not be signed in, and CSRF does not apply to a worker's request. A forged, expired or mismatched token gets a 404, and the view refuses GET.
- **Button identifiers are positional (`0:open`, `1:link`)**, so two link buttons on one push stay apart.
- **Opening a link button marks the notification read**, as tapping the push already does.
- **`tag` per notification**, so a repeat replaces the earlier push instead of stacking.
- **The as-it-happens line also shows for types with a required channel**, because their email was already immediate and the page never said why there was no choice.
- **4:3 images of at least 1350px wide**, as web.dev recommends: desktop Chrome shows 4:3 and Android crops.

## Faked or skipped

- **No real push from the dev server.** Plain HTTP can't subscribe. The worker was tested in Chromium by delivering pushes through DevTools: the title, image, buttons, tag and read link all arrive, and a push without an image or buttons is unchanged. The click handler (`notificationclick`) was not run in a browser. The preview page runs the same steps, and the rebuild needs a test of the worker's click handling.
- **No tests or docs.** `docs/developer/push.md` needs sections on images, buttons and the read route. `docs/developer/notifications.md` needs `realtime_only`. The changelog needs entries for all three.
- **No system check** yet for more than two buttons, or for a `LinkAction` whose address is off the site.
- **The read token isn't revoked when the person signs out everywhere.** It names only one notification, so this matters little. The rebuild should record the decision.
- **The previews page's macOS, Windows, Android and iPhone frames are drawn by hand** from the platforms' documented behaviour, not taken from screenshots.

## What it replaces

Nothing is removed. `required_channels` keeps sending email at once. `realtime_only` is the way to get that without making the email compulsory.

## Decisions

Dated decisions are kept on the prototype issue.
