# django-mvp-community documentation

django-mvp-community gives a [django-mvp](https://github.com/django-mvp/django-mvp) project the
pages and components for keeping people in touch with the site and with each other: a
notifications bell and page, notification preferences, email, browser push, activity feeds with
following, and badges. Each feature builds on an established Django package where a maintained
one exists, and this package supplies the templates, menu entries, Account Center pages and
wiring that join them to your site.

## How it fits with django-mvp

- **It renders in django-mvp's layout.** Its pages and components use django-mvp's app shell,
  django-cotton and daisyUI classes, so they follow your theme. On its own it does nothing useful.
- **It adds to the Account Center.** The notification preferences, the following page and the
  badges page are entries in django-mvp's Account Center menu, and each is present only when its
  extra is installed.
- **It goes above `mvp`.** Some of its templates extend django-mvp's templates of the same
  name, such as the Account Center's landing page, so list `mvp_community` before `mvp` in
  `INSTALLED_APPS`.
- **Each feature is an extra.** The base install depends on Django and django-mvp alone.
  Importing `mvp_community` never imports a package that belongs to an extra.

## Install the package

```bash
pip install django-mvp-community
```

```python
INSTALLED_APPS = [
    # ...
    "mvp_community",
    "mvp",
]
```

Then choose the features you want. Each has its own install steps.

| To give people | Extra | Read |
|---|---|---|
| A bell, a notifications page and notification preferences | `notifications` | [Notifications](notifications.md) |
| Each notification in their browser, even when the site is closed | `push` | [Push](push.md) |
| Email that is queued, logged and delivered through your provider | `mail` | [Mail](mail.md) |
| A feed of recent activity and a way to follow people and objects | `activity` | [Activity](activity.md) |
| Badges they earn, with tiers and progress | `badges` | [Badges](badges.md) |

Install an extra by naming it, for example `pip install "django-mvp-community[notifications]"`.
Push needs the notifications extra as well. The `badges` extra adds no packages: naming it records
that your project uses badges, and the feature is switched on by adding
`mvp_community.contrib.badges` to `INSTALLED_APPS`. The `sharecards` extra is declared and adds no
packages or code yet.

## Reference

[Reference](reference.md) lists the URL namespaces, template tags, system checks and management
command in one place, with a link to the page that describes each.

Any template or component the package ships can be replaced from your project. Each feature's page
says which ones, under **Replace a template or component**.
