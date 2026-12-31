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
| `secret` | `True` hides the name and description from anyone who has not earned the badge. Activity entries written before a badge was made secret still name it. |
| `revocable` | `True` lets a check take back a tier the person no longer reaches. Defaults to `False`, so a person keeps what they earned. |
| `watches` | The models whose saves and deletes re-check the badge, each with the path to the person it is about. See [Check a person when something changes](#check-a-person-when-something-changes). |
| `per_object` | `True` makes the badge earned once for each object, such as each popular post. See [Earn a badge once for each object](#earn-a-badge-once-for-each-object). |

`measure(user)` returns the number the tiers are compared with, such as the comments a person has written.

Two badges with the same slug, a badge with none, a slug that is not a valid slug (letters, numbers, hyphens and underscores) and a slug, name, description or icon longer than the column that stores it (50, 100, 200 and 60 characters) stop the project starting with an `ImproperlyConfigured` error that names the class and the field. A translated name is measured by its text in the source language.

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

The award is marked as made by hand and `badge_awarded` is sent once the transaction commits. It returns `None` and changes nothing when the badge is turned off, when the person already holds the tier, or when they already hold the object for a badge earned once for each object. It raises `Badge.DoesNotExist` for a slug that no badge has.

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

## Manage badges in the admin

The app registers `Badge`, `Award` and `Progress` with `django.contrib.admin`, so staff with the model permissions manage badges without code. Awarding people picks them from a search, so the admin needs your user model registered with `search_fields` (Django's own `UserAdmin` has them).

### Create a badge

1. Open **Badges** and choose **Add badge**.
2. Fill in the name, which fills the slug, then the description and the icon (the name of an icon registered with `EASY_ICONS`). A name the site has not registered is refused with an error on the icon, and a blank icon draws the default.
3. Set **Secret** to hide the name and description from anyone who has not earned it, and leave **Enabled** on. Making a badge secret hides it from then on, but earlier entries in the feed that name it stay as they are.
4. Save. The badge has one tier, and staff award it by hand.

A badge made here is awarded by hand only. It can be edited and deleted, and deleting it deletes its awards. **People who earned it** is kept by the app and is read-only.

### Turn a badge on or off

Tick **Enabled** on the badge, or in the list of badges. A badge that is off is hidden everywhere and cannot be awarded, by hand or by a check. A badge defined in code has only this setting to change: its name, slug, tiers and secret setting come from the code and show read-only, and it cannot be deleted while the code defines it. Turn it off instead. Once you remove a badge's definition from the code, staff can delete the row, and its awards and progress go with it.

### Award a badge by hand

1. Open **Awards** and choose **Add award**, or open the badge and follow **Award this badge to someone**.
2. Pick the person.
3. Pick the badge. A badge with several tiers shows an option for each tier, lowest first, under its name.
4. Save.

Every badge that is on can be chosen, including badges defined in code. The award is made as `badges.award` makes it: it is marked as made by hand, `awarded_by` is the staff member, the badge's count moves on the person's first award of it, and `badge_awarded` is sent once the change commits. A tier the person already holds is refused. A badge earned once for each object is awarded with no object, as `badges.award` does when it is given none.

An award made by hand is never taken back by a check or by `badges_sweep`, even for a revocable badge.

### Take an award back

Open **Awards**, select one or more and choose **Delete selected awards**, or delete a single award. Each award is taken back with `revoke()`, so `badge_revoked` is sent for each and the badges are recounted. An existing award cannot be edited: take it back and award it again.

Taking back an award of a badge defined in code does not stop the person earning it. The next check (`badges.check` or `badges_sweep`) awards it again while their number still reaches the tier. Turn the badge off to stop that.

### See progress

**Progress** lists how far each person has got on each badge, and filters by badge. It is read-only: staff cannot add, change or delete a row, and it goes only when its badge or person is deleted.

## Listen for badges earned and taken back

`badge_awarded` and `badge_revoked` are in `mvp_community.contrib.badges.signals`. Both send the `award`, and `badge_awarded` also sends `backfill`, true when [the sweep](#award-what-people-reached-before-a-badge-existed) found the award rather than the person earning it just now:

```python
from django.dispatch import receiver

from mvp_community.contrib.badges.signals import badge_awarded


@receiver(badge_awarded)
def welcome(sender, award, backfill, **kwargs):
    if not backfill:
        print(f"{award.user} earned {award.badge}")
```

`badge_awarded` is sent once the transaction that made the award commits, so a receiver never hears of an award that was rolled back. `badge_revoked` is sent for each award `revoke()` deletes, and the award it carries still has its user and badge.

## Tell people about the badges they earn

When the notifications extra or the activity extra is installed beside the badges app, each adds one thing for a badge earned. Neither needs a setting, and the badges app imports neither package unless it is installed.

### Notify a person of a badge they earned

With [the notifications extra](notifications.md) installed, a person who earns a tier gets one notification of the type "Badge earned" (key `badge_earned`). Its subject names the badge, and the tier too when the badge has more than one tier, its text is the badge's description, and it links to the person's Badges page (the route `mvp_community_badges:mine`, or no link when your project does not include the badges URLs). A badge earned by hand or found by a check is notified the same way, once for each tier. The subject is written when the badge is earned, in the language of the request that earned it, and is stored as that text, so it does not follow the language of the person who reads it later.

To turn it off, a person clears the "Badge earned" row on the notification preferences page, per channel. The type is listed there like any other you register. In code, use django-generic-notifications' own calls:

```python
from generic_notifications.channels import WebsiteChannel

from mvp_community.integrations.notifications.badges import BadgeEarned

BadgeEarned.disable_channel(person, WebsiteChannel)
```

A person who turned a channel off gets no notification on it.

### See a badge earned in the feed

With [the activity extra](activity.md) installed, the app registers `Badge` with django-activity-stream and records one entry for each badge a person earns, with the person as actor, the verb `earned` and the badge as the action object. When the badge has more than one tier, the entry's description is the tier's name. It appears in the site feed and in the feed of anyone who follows the person, like any other entry, and names the badge by its name:

```python
from actstream.models import Action

earned = Action.objects.actor(person).filter(verb="earned")
```

`Award` is never registered with django-activity-stream. Registering a model adds a relation that deletes its entries along with it, which would remove the entry when an award is taken back.

A badge can be named in an entry but never followed: registering a model lets anyone signed in follow an object of it by its number, which would show a secret or turned-off badge's name on their Following page. The follow routes and the follow control answer "not found" for a badge.

### What neither one sends

- An award [the sweep](#award-what-people-reached-before-a-badge-existed) found was earned long ago, so it sends no notification and writes no entry.
- A secret badge notifies the person who earned it, since it is theirs, but writes no entry, so its name reaches nobody who has not earned it.
- Taking an award back sends nothing and removes no earlier entry.

Both are receivers of `badge_awarded`, connected once, so one award gives exactly one notification and one entry.

## Read a person's badges

`PersonBadges(user, viewer=None)` in `mvp_community.contrib.badges.people` gathers what the pages show about one person. `viewer` is whoever is looking, for the readings that depend on who looks; leave it out and the viewer is read as a signed-out visitor. It runs the same number of queries however many badges, awards and objects there are, and none for someone who is not saved, such as an anonymous visitor, who gets empty results:

```python
from mvp_community.contrib.badges.people import PersonBadges

people = PersonBadges(user)
for entry in people.earned:
    print(entry.badge, entry.tier, entry.times)
```

| Attribute | What it returns |
| --- | --- |
| `earned` | One `EarnedBadge` for each enabled badge the person holds, newest first. |
| `featured(viewer)` | The earned badges the person features and has not hidden. A secret badge is left out unless `viewer` is the person or holds that badge. It asks the database about the viewer only when a featured badge is secret. |
| `featured_to_viewer` | `featured(viewer)` for the `viewer` the object was made with, for a template, which cannot pass an argument. |
| `viewer_is_the_person` | Whether `viewer` is the person gathered for, for a template. |
| `featured_limit` | How many badges the person can feature, from the `featured_limit` setting. |
| `can_feature_more` | Whether the person features fewer badges than the limit. |
| `in_progress` | One `BadgeInProgress` for each enabled badge the person has progress on and holds no tier of, closest to its first tier first. Secret badges and badges earned once for each object are left out. |
| `top_tiers` | The person's highest tier of each enabled badge they hold, as a dictionary from the badge's primary key to a tier. It reads the awards on its own, so it does not load what `earned` loads. |

An `EarnedBadge` has these attributes:

| Attribute | What it is |
| --- | --- |
| `badge` | The `Badge`. |
| `awards` | Every award of it the person holds. |
| `tier` | The highest tier held, as a tier. |
| `earned_at` | When that tier was earned. |
| `value` | The number the badge last measured, or 0 when it has measured none. |
| `next_tier` | The next tier to reach. `None` at the top tier, and for a badge earned once for each object. |
| `featured` | True when any award of the badge is featured. |
| `hidden` | True when every award of the badge is hidden. |
| `times` | How many times a badge earned once for each object was earned, counting awards made by hand. 1 for any other badge. |
| `earned_for` | What a badge earned once for each object was earned for, newest first. |
| `awarded_by` | Who awarded the highest tier by hand, or `None`. |

A `BadgeInProgress` has `badge`, `value` and `next_tier`, the badge's first tier.

## Register the icons badges draw

Badges draw icons by name, so register each one in your `EASY_ICONS` setting. A badge's own icon is the name you give its `icon` attribute, and `badges` is drawn when it has none:

| Name | What it stands for |
| --- | --- |
| `badges` | A badge that has no icon of its own. |
| `badges.secret` | A secret badge the person has not earned, in place of its icon. |
| `badges.featured` | A badge the person features on their profile. |
| `badges.unfeature` | Stopping featuring a badge. |
| `badges.hidden` | A badge the person keeps off their profile. |
| `badges.show` | Showing a hidden badge on the profile again. |
| `badges.earned` | A badge the person has earned. |
| `people` | How many people hold a badge, on the page of every badge. django-mvp's own icon pack has it, so you register it only to change how it looks. |

```python
EASY_ICONS = {
    "default": {
        # ...
        "icons": {
            "badges": "bi bi-award",
            "badges.secret": "bi bi-lock-fill",
            "badges.featured": "bi bi-star-fill",
            "badges.unfeature": "bi bi-star",
            "badges.hidden": "bi bi-eye-slash",
            "badges.show": "bi bi-eye",
            "badges.earned": "bi bi-check2-circle",
            # "people" comes from django-mvp's icon pack. Register it to replace it.
            "people": "bi bi-people",
        },
    },
}
```

## Show people their badges in the Account Center

Add the app's URLs to your project's URL configuration, at the root, to give each signed-in person a Badges page in django-mvp's Account Center:

```python
from django.urls import include, path

urlpatterns = [
    # ...
    path("", include("mvp_community.contrib.badges.urls")),
]
```

The routes are in the namespace `mvp_community_badges`:

| Route | Address | What it does |
| --- | --- | --- |
| `mvp_community_badges:mine` | `account/badges/` | The Badges page, drawn by `AccountBadgesView`. A person who is not signed in is sent to sign in. |
| `mvp_community_badges:choice` | `account/badges/<slug>/<feature or hide>/` | Features a badge on the person's profile, or hides it, in `AwardChoiceView`. It accepts POST only. |

The Badges page lists each badge the person has earned, newest first, with its highest tier and when it was earned. A badge awarded by hand says who awarded it. A badge earned once for each object says how many times and for which objects, each one a link when the object has a `get_absolute_url`. A badge with a next tier shows the person's number and the tier's threshold. Below those, the badges the person has started on but not earned are listed, closest first. A secret badge and a badge earned once for each object are never listed as in progress, and a badge that staff have turned off is not listed anywhere on the page. A person with nothing earned and nothing in progress sees a page that says so.

The page links to the page of every badge when the route named by `list_url` in `MVP_COMMUNITY_BADGES` resolves, and draws no link when it does not.

The page draws these icons, so register them as [described above](#register-the-icons-badges-draw): `badges` (the menu entry, the overview card and the link to the page of every badge), `badges.featured`, `badges.unfeature`, `badges.hidden`, `badges.show` and `badges.secret`, and the icon of each badge it lists.

The app adds a Badges entry to the Community group of the Account Center menu, because the app is installed. The Account Center's overview shows a Badges card that leads to the page, and it shows the card only when you have included the app's URLs.

### Feature or hide a badge

Each earned badge has two actions. Feature on your profile puts the badge among those the profile shows, and Hide from your profile keeps it off. A choice applies to every tier and every object the person has earned of that badge. Featuring a hidden badge shows it again, and hiding a featured badge stops featuring it. A person can feature `featured_limit` badges, 3 unless you set it. At the limit, featuring another changes nothing and a warning message says so; the person stops featuring one first. Each action is a button of a form for its row, with the choice in the button's `value`, so it works with no script.

Asking to feature or hide a badge that does not exist, is turned off or that the person has not earned changes nothing and gets one answer for all three: a redirect to the Badges page with a warning message. The page cannot be used to find out whether a secret badge exists.

The choices use Django's messages framework, so your base template must draw `messages`, as django-mvp's does.

## Show every badge on one page

`BadgeListView` is the page of every badge. Anyone can open it, signed in or not. You mount it at an address of your choosing, because only your project knows where it belongs:

```python
from mvp_community.contrib.badges.views import BadgeListView

urlpatterns = [
    # ...
    path("badges/", BadgeListView.as_view(page_lead="Every badge there is."), name="badges"),
]
```

Name the route in `MVP_COMMUNITY_BADGES["list_url"]`, `"badges"` unless you set it, so the Badges page can link to it. When no route has that name, the Badges page draws no link and raises no error.

The page lists the enabled badges, the most earned first and then by slug, 30 to a page. Each badge is a card with its icon, name, description, how many people have earned it and, when the badge has more than one tier, its tiers with their thresholds. A badge that staff have turned off is not listed. When there are no badges the page says so.

A signed-in person also sees their highest tier of each badge they hold, marked on its card, and a tier they have reached is drawn filled and announced as reached to assistive technology, and a tier they have not is drawn as an outline, so no tier is told apart by colour alone. A person who is not signed in sees no tiers. The page also links a signed-in person to their Badges page when the app's URLs are included, and draws no link when they are not.

`BadgeListView` is an `MVPListView`, so everything that view takes, as class attributes or as arguments to `as_view()`, works here too. `page_lead` is a line drawn under the title, and `page_title` and `breadcrumbs` change the heading and the trail:

```python
BadgeListView.as_view(page_title="Achievements", page_lead="What you can earn here.")
```

The page puts `held` in the template context, a dictionary of each badge the viewer holds, by the badge's primary key, to the highest tier they hold. It runs the same number of queries for 3 badges as for 30.

A secret badge the viewer does not hold is drawn with a lock, the words "Secret badge" and how many people hold it, and nothing else. Its name, description, slug, icon and tier names are not in the page at all, and its card has no `id` made from the slug, so a secret badge cannot be found by reading the page or by following a link to it. Everyone who is not signed in sees every secret badge this way. A person who holds a secret badge sees it in full.

To replace the page, put a template at `mvp_community/badges/list.html` in your own `templates` directory. To replace one card, put a template at `cotton/mvp_community/badges/card.html` there instead; the [components](#show-badges-in-your-own-templates) describe its attributes.

## Show a person's featured badges on their profile

Your project draws its own profile page, so you place the badges where they belong. Put the `featured` component on the page with the person whose profile it is:

```django
<c-mvp_community.badges.featured :user="person" />
```

`user` is the person whose profile the page shows, the object and not text, so it takes a leading colon. The component draws a card of exactly the badges the person has chosen to feature on their Badges page, each with the highest tier they hold and, for a badge earned once for each object, how many times. A badge they hid, and a badge staff turned off, is not drawn.

What the card shows depends on who looks:

- On someone else's profile, or signed out, it draws nothing when the person features no badge, so the page keeps no empty box.
- On a person's own profile with badges featured, the card has a Change link to their Badges page.
- On a person's own profile with badges earned and none featured, the card links to their Badges page to choose some.
- On a person's own profile with nothing earned, it draws nothing.

The links need the Badges page, so include `mvp_community.contrib.badges.urls`. Without it the component still draws the featured badges and draws no link, with no error.

A secret badge a person features follows the same rule as everywhere else: its name, description, slug and icon are drawn only to the person and to someone who holds that badge too. Another person and a signed-out visitor see the card without it, and see no card at all when it was the only one.

The demo draws the component on the page of each person, at `/people/<pk>/`.

### Read a person's badges in a template

The `person_badges` tag gathers the badges of one person for the page being drawn, in the library `mvp_community_badges`. It reads the viewer from `request.user`, so the context needs the `request` context processor, and a page without a request is drawn for a signed-out visitor:

```django
{% load mvp_community_badges %}
{% person_badges person as theirs %}
{% for entry in theirs.featured_to_viewer %}
  {{ entry.badge.display_name }}
{% endfor %}
```

It returns a `PersonBadges` with its `viewer` set to the person looking, so `theirs.earned`, `theirs.featured_to_viewer`, `theirs.in_progress` and `theirs.featured_limit` are the ones [described above](#read-a-persons-badges). Use `featured_to_viewer` and not `earned` to draw what a person features on their profile, so a secret badge stays hidden from people who may not see it.

## Show badges in your own templates

Ten Cotton components draw badges. Each is one template, so you replace one by putting a template of the same name in your own `templates/cotton/mvp_community/badges/` directory. Every tier is drawn with its name, so a tier is never told apart by colour alone.

Pass lists and objects with a leading colon, as `:badge="badge"`, so the component receives the object and not text.

| Component | What it draws |
| --- | --- |
| `<c-mvp_community.badges.medal>` | A badge's icon in a hexagon. It is decoration, hidden from assistive technology, so put the badge's name beside it. |
| `<c-mvp_community.badges.tier>` | A tier as a small label with its name. |
| `<c-mvp_community.badges.badge>` | One badge on one line: its medal, its name, and its tier when the badge has more than one. |
| `<c-mvp_community.badges.list>` | A row of badges that wraps onto as many lines as it needs. It draws nothing for an empty list. |
| `<c-mvp_community.badges.progress>` | How far a person is towards a tier: a bar, and the numbers as text. |
| `<c-mvp_community.badges.award_row>` | One earned badge as a row of the Badges page, with its choices. |
| `<c-mvp_community.badges.progress_row>` | One badge in progress as a row of the Badges page. |
| `<c-mvp_community.badges.account_card>` | The Account Center card that leads to the Badges page. |
| `<c-mvp_community.badges.card>` | One badge on the page of every badge, with its tiers and how many people hold it. A secret badge the viewer does not hold is a lock and a count. |
| `<c-mvp_community.badges.featured>` | A card of the badges a person features on their profile, for the viewer looking. It draws nothing when there is nothing to show. |

The attributes of each:

| Component | Attribute | What it does |
| --- | --- | --- |
| `medal` | `icon` | The icon's name. Defaults to `badges`. |
| `medal` | `variant` | The colour of the tier, a daisyUI colour such as `warning`. Defaults to `primary`. |
| `medal` | `earned` | Draws the medal in the tier's colour. Without it the medal is grey. |
| `medal` | `locked` | Draws the `badges.secret` icon in place of the badge's own. |
| `medal` | `size` | `sm` beside a line of text, or `md` (the default). |
| `tier` | `tier` | The tier, from a badge's `tiers` or an `EarnedBadge`'s `tier`. The component draws nothing without one. |
| `tier` | `threshold` | Adds the number the tier takes after its name. |
| `tier` | `outline` | Draws the label as an outline, for a tier not yet reached. |
| `badge` | `badge` | The `Badge`. |
| `badge` | `tier` | The tier held. It is drawn only when the badge has more than one tier. |
| `badge` | `times` | How many times the badge was earned. Shown when above 1. |
| `list` | `entries` | A person's `earned` or `featured(viewer)`. |
| `progress` | `tier` | The tier being worked towards. The component draws nothing without one. |
| `progress` | `value` | Where the person is. The bar stops at the tier's threshold and the text keeps the real number. |
| `award_row` | `entry` | An `EarnedBadge` from `PersonBadges.earned`. |
| `award_row` | `can_feature` | Whether the person can feature one more badge, `PersonBadges.can_feature_more`. |
| `award_row` | `limit` | How many badges a person can feature, `PersonBadges.featured_limit`. |
| `progress_row` | `started` | A `BadgeInProgress` from `PersonBadges.in_progress`. |
| `card` | `badge` | The `Badge`. Its `award_count` is the number of people shown. |
| `featured` | `user` | The person whose profile it is. |
| `card` | `held` | The viewer's highest tier of the badge, such as the viewer's entry in `held`. Leave it out for a viewer who does not hold the badge, and the card marks no tier as reached. |

`account_card` takes no attributes. To replace the Badges page itself, put a template at `mvp_community/badges/account.html` in your own `templates` directory.

For example, a profile can list what a person has earned and how far they are from the next badge:

```django
<c-mvp_community.badges.list :entries="badges.earned" />
{% for item in badges.in_progress %}
  <c-mvp_community.badges.progress :tier="item.next_tier" :value="item.value" />
{% endfor %}
```

Put the person's `PersonBadges` in the view's context as `badges`, or get one in the template with the [`person_badges` tag](#read-a-persons-badges-in-a-template).

### Replace a component

Each component is one file, and a template of the same path in your project's `templates` directory replaces it. The ten are:

| Component | Path to put in your `templates` directory |
| --- | --- |
| `medal` | `cotton/mvp_community/badges/medal.html` |
| `tier` | `cotton/mvp_community/badges/tier.html` |
| `badge` | `cotton/mvp_community/badges/badge.html` |
| `list` | `cotton/mvp_community/badges/list.html` |
| `progress` | `cotton/mvp_community/badges/progress.html` |
| `account_card` | `cotton/mvp_community/badges/account_card.html` |
| `award_row` | `cotton/mvp_community/badges/award_row.html` |
| `progress_row` | `cotton/mvp_community/badges/progress_row.html` |
| `card` | `cotton/mvp_community/badges/card.html` |
| `featured` | `cotton/mvp_community/badges/featured.html` |

Your project's `templates` directory must come before the app's in `TEMPLATES["DIRS"]` or be found first by a loader, as for any template you override. Every other component and page keeps drawing as before, and every page that draws the one you replaced uses your version.

## What is stored

| Model | One row is |
| --- | --- |
| `Badge` | A badge, under its slug. `enabled` turns it off everywhere. `award_count` is the number of people who hold any tier of it. |
| `Award` | One person holding one tier of one badge, or one tier for one object. |
| `Progress` | How far one person has got on one badge: the last number its `measure` returned. |

`award_count` moves by one on a person's first award of a badge, so a second tier for the same person leaves it unchanged, and it is recounted after awards are taken back.

## Keep the stored badges in step with the code

After every `migrate`, the package stores a `Badge` row for each badge defined in code, and updates a row's name, description, icon and secret setting where the code differs. It never changes `enabled`, which staff control. A badge made in the admin under the slug of a badge you later define in code is left as staff wrote it, a warning in the `mvp_community.contrib.badges.checker` log names the slug, and the code's definition is not checked: rename one of them. A badge you add to your code gets its row at the next `migrate` or `badges_sweep`. The `BadgeChecker` class does this work, and `BadgeChecker().sync()` runs it on demand:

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
