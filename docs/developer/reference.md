# Reference

Everything a project can reach that is not specific to one page of a feature, in one place. Each
row links to the page that describes it.

## Settings

| Setting | Extra | Read |
|---|---|---|
| `MVP_COMMUNITY_BADGES` | `badges` | [Badges](badges.md) |
| `MVP_COMMUNITY_PUSH_ICON` | `push` | [Push](push.md) |
| `PUSH_NOTIFICATIONS_SETTINGS`, with `WP_PRIVATE_KEY` and `WP_CLAIMS` | `push` | [Push](push.md#check-your-settings) |

The notifications, mail and activity extras read the settings of the packages they are built on,
which their own pages name.

## URL namespaces

Each extra's URLs are included at the root of your site, beside `mvp.urls`.

| Namespace | Extra | Page |
|---|---|---|
| `mvp_community_notifications` | `notifications` | [Pages and routes](notifications.md#pages-and-routes) |
| `mvp_community_push` | `push` | [Pages and routes](push.md#pages-and-routes) |
| `mvp_community_activity` | `activity` | [Pages and routes](activity.md#pages-and-routes) |
| `mvp_community_badges` | `badges` | [Badges](badges.md) |

## Template tags

| Library | Tag | Returns |
|---|---|---|
| `mvp_community_notifications` | `notifications_unread_count` | The signed-in person's unread notifications on the site, or `None` |
| `mvp_community_notifications` | `notification_unsubscribe_url` | The address that turns email off for the given types, or an empty string |
| `mvp_community_notifications` | `notification_type_name` | A notification type's name from its key |
| `mvp_community_activity` | `followers_of` | The people who follow an object |
| `mvp_community_activity` | `followed_activity` | What a person follows, as the feed shows it |
| `mvp_community_activity` | `follow_control_url` | The address that draws an object's follow control alone |
| `mvp_community_badges` | `person_badges` | A person's badges: see [Badges](badges.md) |

The notifications and activity tags are described under
[Template tags](notifications.md#template-tags), [Count followers in your own
template](activity.md#count-followers-in-your-own-template) and [Address a follow control on its
own](activity.md#address-a-follow-control-on-its-own).

## System checks

| ID | Level | Extra | Reported when |
|---|---|---|---|
| `mvp_community.E001` | Error | `notifications` | A notification type names the library's own `EmailChannel` instead of the registered email channel. Name `NotificationEmailChannel` |
| `mvp_community.E002` | Error | `push` | `WP_PRIVATE_KEY` is missing or empty, or `WP_CLAIMS` is missing or has no `sub`. Each is reported on its own |
| `mvp_community.W001` | Warning | `push` | A notification type names more than two push buttons |
| `mvp_community.W002` | Warning | `push` | A push link button has an address with a host instead of a path |
| `mvp_community.W003` | Warning | `notifications` | The `notifications.realtime` icon is not registered in `EASY_ICONS` and a type sends its email as it happens |

Run `python manage.py check --deploy` before a release: production servers usually do not run the
checks on start.

## Management commands

| Command | Extra | What it does |
|---|---|---|
| `badges_sweep` | `badges` | Checks every person against every badge, awards what they have reached, takes back what a revocable badge no longer measures and recounts the holders. It never takes back an award made by hand. See [Badges](badges.md) |

## Notification frequencies

The notifications extra registers a weekly digest, `WeeklyFrequency`, with the key `weekly`,
beside the daily digest and real-time email that django-generic-notifications provides. See
[Send digests](notifications.md#send-digests).
