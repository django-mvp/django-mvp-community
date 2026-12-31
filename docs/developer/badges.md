# Badges

Badges are things a person earns on your site, such as "Commenter" for writing a first comment. You define each badge in code, give it tiers (a Commenter badge might have tiers at 1, 10 and 100 comments), and the package stores who has earned which tier. Unlike the notifications, activity and mail extras, badges keep their own records, so they are a Django app that you add to `INSTALLED_APPS` on its own. A project that does not add it gets no badge tables.

Badges are built on this package's own models and add no other packages.

## Install badges

1. Install the `badges` extra. It adds no packages; naming it records that your project uses badges:

   ```bash
   pip install "django-mvp-community[badges]"
   ```

2. Add the app to `INSTALLED_APPS`:

   ```python
   INSTALLED_APPS = [
       # ...
       "mvp_community",
       "mvp_community.contrib.badges",
   ]
   ```

3. Create the tables, and a row for each badge your code defines:

   ```bash
   python manage.py migrate
   ```

## Define a badge

Create a `badges.py` in any installed app. The package imports it when the project starts and registers each class decorated with `@badges.register`:

```python
from django.utils.translation import gettext_lazy as _

from comments.models import Comment
from mvp_community.contrib import badges


@badges.register
class Commenter(badges.BadgeDefinition):
    slug = "commenter"
    name = _("Commenter")
    description = _("Wrote comments")
    icon = "comment"
    tiers = [1, badges.Tier(10, _("Regular")), badges.Tier(100, _("Veteran"))]

    def measure(self, user):
        return Comment.objects.filter(author=user).count()
```

A `BadgeDefinition` has these attributes:

| Attribute | What it does |
| --- | --- |
| `slug` | Ties the badge to its stored row. Required, unique, and never changed once people have earned the badge. |
| `name` | The badge's name. |
| `description` | What it takes to earn it, in a sentence. |
| `icon` | The name of an icon you register in your `EASY_ICONS` setting. Defaults to `badges`. |
| `tiers` | The levels of the badge: a list of numbers, `Tier` objects, or both. Defaults to one tier at 1. |
| `secret` | `True` hides the name and description from anyone who has not earned the badge. |

`measure(user)` returns the number the tiers are compared with, such as the comments a person has written.

Two badges with the same slug, or a badge with none, stop the project starting with an `ImproperlyConfigured` error that names the problem.

## Name and colour a tier

A tier is a threshold, and may carry a name and a colour. Write `badges.Tier(threshold, name, variant)`, or give a bare number where you want the defaults. `get_tiers()` on a definition returns the tiers sorted by threshold, as `TierInfo` objects with these attributes: `number` (counting from 1), `threshold`, `name`, `variant`, `only` and `shown`.

- `tier_infos(tiers)` in `mvp_community.contrib.badges.definitions` does the naming and colouring for a list of `Tier` objects sorted by threshold. `get_tiers()` calls it, and a badge staff create in the admin, which has one tier, uses it too.
- A tier with no name is called "Tier 2" and the like, from its position, so a tier is never told apart by colour alone.
- A tier with no colour takes one from the ladder, from the top tier down: warning, info, secondary, then neutral. A badge with one tier is primary. Set `variant` to a daisyUI colour such as `"error"` to choose your own.
- `shown` is true when the badge has more than one tier. A badge with one tier needs no tier label.

## Set how badges behave

The app reads one setting, `MVP_COMMUNITY_BADGES`, a dictionary. Each key may be set on its own:

```python
MVP_COMMUNITY_BADGES = {
    "featured_limit": 3,
    "list_url": "badges",
}
```

| Key | Default | What it does |
| --- | --- | --- |
| `featured_limit` | `3` | How many badges a person can feature on their profile. |
| `list_url` | `"badges"` | The name of the route of the page of every badge, which other pages link to when the name resolves. |

The app's own code reads a key with `mvp_community.contrib.badges.conf.setting(name)`, which returns your value or the default.

## Award and take back awards in code

Each earned tier is an `Award`, stored by `Award.objects.grant`. `Award.objects` is an `AwardQuerySet`, which carries every way an award is given or taken, so a check, the admin and your own code share one path. A database constraint allows one award for each person, badge and tier, and one for each person, badge, tier and object, so two awards made at the same moment give one. `grant` returns `None` for the one that lost:

```python
from mvp_community.contrib.badges.models import Award, Badge

badge = Badge.objects.get(slug="commenter")
award = Award.objects.grant(user, badge, tier=2)
```

`grant` takes these arguments after the person and the badge:

- `tier`, counting from 1.
- `obj`, what the award is for, when a badge is earned once for each object. It is stored as a content type and the text of the object's key, so a model keyed by a UUID works.
- `by`, the person who awards it by hand. It sets `by_hand`, which keeps a check from taking the award back, and `awarded_by`, which records who. Deleting that person clears `awarded_by` and leaves `by_hand` set.
- `backfill`, true when the award was found by a sweep rather than earned just now.

A new tier takes the `featured` and `hidden` choices the person made for the badge's highest earlier tier. Once the change is committed, `badge_awarded` is sent with the `award` and `backfill`.

Take awards back with `revoke()` on any set of awards. It deletes them, sends `badge_revoked` with each `award`, and recounts each badge:

```python
Award.objects.filter(user=user, badge=badge).revoke()
```

`Award.objects.shown()` returns the awards of enabled badges that the person has not hidden.

## What is stored

| Model | One row is |
| --- | --- |
| `Badge` | A badge, under its slug. `enabled` turns it off everywhere. `award_count` is the number of people who hold any tier of it. |
| `Award` | One person holding one tier of one badge, or one tier for one object. |
| `Progress` | How far one person has got on one badge: the last number its `measure` returned. |

`award_count` moves by one on a person's first award of a badge, so a second tier for the same person leaves it unchanged, and it is recounted after awards are taken back.

## Keep the stored badges in step with the code

After every `migrate`, the package stores a `Badge` row for each badge defined in code, and updates a row's name, description, icon and secret setting where the code differs. It never changes `enabled`, which staff control. A badge you add to your code gets its row at the next `migrate`. The `BadgeChecker` class does this work, and `BadgeChecker().sync()` runs it on demand:

```python
from mvp_community.contrib.badges.checker import BadgeChecker

BadgeChecker().sync()
```

The step does nothing when the migration it follows has no badge tables, so `python manage.py migrate mvp_community_badges zero` removes them cleanly.

## Read the registry

`badges.registry` is the `BadgeRegistry` holding every definition by slug. `registry.get(slug)` returns one definition or `None`, and `registry.all()` returns them in the order they were registered.

## Why badges are an app of their own

The other extras add no tables, so adding a package is all a project does. Badges must store who earned what, which needs tables of this package's own. Making them an app that you add to `INSTALLED_APPS` keeps those tables out of every project that does not use badges.

## Why a badge has a row as well as a definition

The definition is the rules and the row is the badge's place in the database. Awards point at the row, so staff can turn a badge off, and so a badge you later remove from your code is still shown by the name and description its row kept.
