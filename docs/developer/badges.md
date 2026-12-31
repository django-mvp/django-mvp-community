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
| `revocable` | `True` lets a check take back a tier the person no longer reaches. Defaults to `False`, so a person keeps what they earned. |
| `watches` | The models whose saves and deletes re-check the badge, each with the path to the person it is about. See [Check a person when something changes](#check-a-person-when-something-changes). |
| `per_object` | `True` makes the badge earned once for each object, such as each popular post. See [Earn a badge once for each object](#earn-a-badge-once-for-each-object). |

`measure(user)` returns the number the tiers are compared with, such as the comments a person has written.

Two badges with the same slug, or a badge with none, stop the project starting with an `ImproperlyConfigured` error that names the problem.

## Name and colour a tier

A tier is a threshold, and may carry a name and a colour. Write `badges.Tier(threshold, name, variant)`, or give a bare number where you want the defaults. `get_tiers()` on a definition returns the tiers sorted by threshold, as `TierInfo` objects with these attributes: `number` (counting from 1), `threshold`, `name`, `variant`, `only` and `shown`.

- `tier_infos(tiers)` in `mvp_community.contrib.badges.definitions` does the naming and colouring for a list of `Tier` objects sorted by threshold. `get_tiers()` calls it, and a badge staff create in the admin, which has one tier, uses it too.
- A tier with no name is called "Tier 2" and the like, from its position, so a tier is never told apart by colour alone.
- A tier with no colour takes one from the ladder, from the top tier down: warning, info, secondary, then neutral. A badge with one tier is primary. Set `variant` to a daisyUI colour such as `"error"` to choose your own.
- `shown` is true when the badge has more than one tier. A badge with one tier needs no tier label.

## Check a person against the badges

Call `badges.check(user)` when something a badge measures may have changed. It calls `measure` for every enabled badge, awards each tier the number reaches, and stores the number as the person's progress:

```python
from mvp_community.contrib import badges

result = badges.check(user)
result.awarded  # the awards made by this check
result.revoked  # how many awards it took back
```

`check` returns a `CheckResult` with those two attributes. `BadgeChecker().check_many(users)` in `mvp_community.contrib.badges.checker` checks a group of people at once, reading their awards and progress in two queries.

- A person who jumps from 0 to 120 on a badge with tiers at 1, 10 and 100 is given all three tiers, each as its own award. Checking again adds nothing and announces nothing.
- A number below 0 counts as 0.
- Pass `slugs=["commenter"]` to check only the badges you name.
- A badge keeps its tiers when the number falls. A badge with `revocable = True` takes back the tiers the person no longer reaches, sends `badge_revoked` for each, and recounts the badge.
- An award made by hand is never taken back by a check, even on a revocable badge. A tier a person holds by hand that the number later reaches is not awarded a second time, and stays an award by hand.
- A badge staff turned off is neither awarded nor taken back, and its awards are kept.
- A badge added to your code has no row until the next `migrate` or [sweep](#award-what-people-reached-before-a-badge-existed), and a check skips it until then.
- Someone who is not saved, or not signed in, gets an empty result and nothing is stored.

A check stores progress only when the number changed. A person with no progress row is at 0.

## Check a person when something changes

Set `watches` to a dictionary from a model to the path that leads from an object of that model to the person it is about. The package then checks that person after the object is saved or deleted, so you do not call `badges.check` yourself:

```python
@badges.register
class Commenter(badges.BadgeDefinition):
    slug = "commenter"
    tiers = [1, 10, 100]
    watches = {Comment: "author"}

    def measure(self, user):
        return Comment.objects.filter(author=user).count()
```

A path crosses relations with double underscores. `{Comment: "post__author"}` checks the author of the post a comment is on.

- The check runs once the transaction commits. A change that is rolled back checks nobody.
- A delete checks the person too, so a revocable badge takes back what the person no longer reaches.
- A path that ends at `None` checks nobody.
- Each person is checked against the badges that watch the model and lead to them, and no others.
- A model that no badge watches costs nothing: the package does no queries for it.
- Two watched objects saved in one transaction check their person once for each object, not once in all.
- A change made with `QuerySet.update()` or `bulk_create()` sends no signal, so nothing is checked. Run the sweep, or call `badges.check`, after one.

## Award what people reached before a badge existed

Run the sweep after you add a badge whose measure people already meet:

```bash
python manage.py badges_sweep
```

It makes the row of every badge defined in code, checks every person against every badge 500 people at a time, and prints how many awards it added and took back. A line for each chunk appears with `-v 2`.

- Awards the sweep adds send `badge_awarded` with `backfill` set to true, so a receiver can stay quiet about badges earned long ago.
- A revocable badge takes back the awards its measure no longer supports, other than awards made by hand.
- A badge staff turned off is neither awarded nor taken back.
- Every badge's `award_count` is recounted, so the sweep also repairs a count that is wrong.
- A second run adds and takes back nothing, and changes no count or progress.

`BadgeChecker().sweep(chunk_size=500, on_chunk=None)` in `mvp_community.contrib.badges.checker` does the same from code and returns a `CheckResult`. The optional `on_chunk` is called after each chunk with the number of people in it and that chunk's `CheckResult`.

## Earn a badge once for each object

Set `per_object = True` and write `objects(user)` in place of `measure`. It returns the model instances the person has earned the badge for, and the person is awarded the badge once for each:

```python
@badges.register
class PopularPost(badges.BadgeDefinition):
    slug = "popular-post"
    name = _("Popular post")
    per_object = True
    revocable = True

    def objects(self, user):
        return Post.objects.filter(author=user, likes__gte=10)
```

The person's progress is the number of objects. An object returned twice is awarded once, and a model keyed by a UUID works like any other. A revocable badge takes back the awards for objects no longer returned, other than awards made by hand.

## Award a badge by hand

`badges.award(user, badge, by, obj=None, tier=1)` awards one tier. `badge` is a `Badge` or its slug, and `by` is the staff member awarding it, which is required:

```python
award = badges.award(user, "commenter", by=request.user, tier=2)
```

The award is marked as made by hand and `badge_awarded` is sent once the transaction commits. It returns `None` and changes nothing when the person already holds the tier, or the object for a badge earned once for each object. It raises `Badge.DoesNotExist` for a slug that no badge has.

`badges.revoke(awards)` takes a queryset of awards back, and returns how many it took:

```python
from mvp_community.contrib.badges.models import Award

badges.revoke(Award.objects.filter(user=user, badge__slug="commenter"))
```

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

It returns how many awards it took back.

`Award.objects.shown()` returns the awards of enabled badges that the person has not hidden.

## What is stored

| Model | One row is |
| --- | --- |
| `Badge` | A badge, under its slug. `enabled` turns it off everywhere. `award_count` is the number of people who hold any tier of it. |
| `Award` | One person holding one tier of one badge, or one tier for one object. |
| `Progress` | How far one person has got on one badge: the last number its `measure` returned. |

`award_count` moves by one on a person's first award of a badge, so a second tier for the same person leaves it unchanged, and it is recounted after awards are taken back.

## Keep the stored badges in step with the code

After every `migrate`, the package stores a `Badge` row for each badge defined in code, and updates a row's name, description, icon and secret setting where the code differs. It never changes `enabled`, which staff control. A badge you add to your code gets its row at the next `migrate` or `badges_sweep`. The `BadgeChecker` class does this work, and `BadgeChecker().sync()` runs it on demand:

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
