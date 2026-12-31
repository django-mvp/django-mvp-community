# Research: Badges people earn, with tiers and progress

## Prior art

No maintained Django package awards badges. pinax-badges, django-badgify and django-gamification
stopped before Django 4 and declare no support for it; askbot and the Open edX credentials service
keep badges inside larger GPL or AGPL products, so neither can be a dependency. The ideas the
design takes, each from the project that documents it:

- **Badges defined in code and tied to stored rows by a stable slug**, so a badge can be renamed
  without losing who earned it: Discourse's system badges, askbot and django-badgify.
- **One shape for one-off, incremental and tiered badges**: Google Play Games has standard and
  incremental achievements, and its achievements can be hidden until unlocked
  ([Achievement reference](https://developers.google.com/android/reference/com/google/android/gms/games/achievement/Achievement)).
- **A person chooses which badges show on their profile**: Discourse lets each person pick
  favourite badges for their user card; GitHub lets a person hide achievements.
- **How many people earned a badge, shown beside it**: Discourse's and Stack Exchange's badge pages.
- **Progress toward the next tier**: people speed up as a goal gets closer (Kivetz, Urminsky and
  Zheng, *The goal-gradient hypothesis resurrected*, Journal of Marketing Research, 2006).
- **Tiers never told apart by colour alone**: WCAG 2.2,
  [1.4.1 Use of Color](https://www.w3.org/WAI/WCAG22/Understanding/use-of-color.html).

Mistakes earlier packages made that the design avoids: a per-person copy of each badge, checking
then creating an award without a constraint (two checks at once give two awards), a hard-coded
`auth.User`, bulk creates that skip signals, and taking badges away without the badge saying so.

## Assumptions checked

What the specification assumes already works, run or read on 2026-12-31.

| Assumption | How it was checked | Result |
|---|---|---|
| The Account Center overview can gain a card for badges the way it has one for notifications and following | Read `mvp_community/templates/mvp/account/overview.html` on `main`: it extends django-mvp's overview and draws each card only when `{% url … as %}` resolves. Opened `/account/` on the prototype signed in: it links to `/account/badges/` | Holds |
| The Badges entry can join the package's Account Center group | Read `mvp_community/integrations/menus.py` on `main`: extras append to one "Community" group. `tests/test_integrations/test_activity/test_menus.py` shows the entry follows the installed app and the card follows the URLs | Holds; the spec follows that split |
| A "Badge earned" type appears on the notification preferences page without changing it | Read `NotificationPreferencesView` on `main`: it lists every registered type. Opened `/account/notifications/` on the prototype signed in: "Badge earned" is listed | Holds |
| An activity entry can name a badge | Read `cotton/mvp_community/activity/entry.html` and `name.html` on `main`: an object with no address is named in plain text | Holds |
| The page of every badge works signed out | Opened `/badges/` on the prototype signed out: 200, no viewer tiers | Holds |
| The person page can show featured badges | Opened `/people/1/` on the prototype: the featured badges list is drawn | Holds |
| Icons for the badges' components come with the package | Searched `mvp_community` on `main` for icon definitions: none. The activity documentation has the project register its icon names, and an unregistered name raises an error | Does not hold; the spec has the documentation name the icons to register, as the other extras do |
| The badges app can import without any extra installed | Read `tests/test_smoke.py` on `main`: it imports every module outside `mvp_community.integrations` with each extra's packages blocked, under an `INSTALLED_APPS` of auth, contenttypes and `mvp_community` only | Holds for imports, but a models module of an app missing from that list cannot be imported, so that test's settings will need the badges app |
| A user model keyed by UUID works | Read `tests/settings.py` and `tests/conftest.py` on `main`: the suite has a UUID user model and a fixture that switches to it. The prototype stores the object an award is for as a string id | Holds |

## The maintainer's notes, answered

Each note in `planning-notes.md`, under its own words.

- **"G10 does not need to be expected. The names "badges" is fines. Go ahead with everything."** —
  adopted. The app, its extra, its routes and its components use the name "badges"; G10 is already
  in `GOALS.md`, so nothing about it changes.
- **"The prototype is perfectly fine for now."** — adopted as the guide to the look. The templates
  and components are the starting point; everything behind them is rebuilt test-first.
- **The approved plan** (own app `mvp_community.contrib.badges`, a `badges` extra with no packages,
  `AUTH_USER_MODEL`, revocable off by default, database constraints, no Celery, one setting) —
  adopted as written.
- **The prototype's "Duplication to remove" and "Faked or skipped" lists** — adopted, each as work
  in the plan (see "What the prototype faked" below).
- **Out of scope as approved** (points, levels, leaderboards, streaks, Open Badges export, team
  badges, nominations, claim codes) — adopted; none is built.

## What the prototype faked, and what the build does instead

| Faked or skipped in the prototype | The build |
|---|---|
| No tests, docs or changelog | Test-first for every behaviour, `docs/developer/badges.md`, a changelog fragment, the README |
| Icon names defined only in the demo's settings | The documentation names every icon the app draws and the project registers them, as the activity extra does (decision 5 of the specification). The demo registers them in its own settings |
| `check()` re-syncs every code badge to its row on each call, one query per badge | Rows are made and kept in step once after `migrate` and by the sweep. A check reads the rows of the badges it checks in one query and creates any that is missing |
| `badges_sweep` checks people one at a time and recounts with a `COUNT` after every award | The sweep walks people in chunks, reads each chunk's awards and progress in two queries, and writes changed progress in bulk. A badge's count of people moves by one when a person's first award of it is stored, and is recounted once per badge after a take-back and by the sweep |
| Revoking a per-object badge loads all of the person's awards into Python | The awards that no longer apply are found and deleted by one query that excludes the objects still returned |
| No translation files | Every string is marked for translation; the English catalogue is regenerated at the end of the build |
| Accessibility checked by structure only | Kept: medals are decorative with the name as text, the progress bar carries its numbers as text, tiers are named as well as coloured. The tests assert the hooks a person using a screen reader depends on |
| Duplicated forms and branches (`award_row.html`, `AwardChoiceView`, `tier and not tier.only`, per-object content type lookups) | One form per row with the choice on the button, a table of choices in the view, one `TierInfo.shown`, one content type lookup per model |

## What already exists

One line per piece the plan adds: what it is, where the search stopped, what was found.

- A registry of definitions found at start-up — step 4: Django's `autodiscover_modules("badges")`
  does the finding; the registry itself is a dict of definitions (new, 3 lines of logic).
- Dispatching a check after commit — step 4: `transaction.on_commit` and `post_save`/`post_delete`.
- One award per person per tier, whatever runs at once — step 4: `UniqueConstraint` with a
  condition; `IntegrityError` inside `transaction.atomic()` is the loser's path.
- What an award was earned for — step 4: `GenericForeignKey` and `ContentType`, with the object's
  key stored as text so a UUID key works.
- A list page with paging — step 3: `mvp.views.MVPListView` (installed django-mvp), `MVPTemplateView`
  for the Badges page.
- Account Center menu entries — step 2: `mvp_community.integrations.menus._community_group`.
- The overview card — step 2: `mvp_community/templates/mvp/account/overview.html` draws a card when
  `{% url … as %}` resolves; badges add one line of the same shape.
- A card, a list row with an action, a section, a grid, an empty state, a label, a progress bar, a
  shape that crops content, an icon — step 3: daisy-cotton and django-mvp components
  (`c-card`, `c-list`, `c-mvp.list.row`, `c-mvp.list.row.action`, `c-mvp.section`, `c-mvp.grid`,
  `c-mvp.page.list.empty`, `c-badge`, `c-progress`, `c-mask`, `c-icon`), found with
  `manage.py cotton_components`. Searches for a medal, an award, a progress bar with numbers and an
  icon in a coloured shape found only `c-mask`, `c-progress` and `c-badge`, which the new
  components are built from.
- The medal, the tier, one badge, a list of badges, progress with its numbers, the account card,
  the award row, the progress row, the page-of-every-badge card and the featured component —
  step 7: ten new Cotton components, each a composition of the above; none of them exists in the
  repo, django-mvp or daisy-cotton.
- A page for signed-in people — step 4: `LoginRequiredMixin`.
- Showing messages after a choice — step 4: `django.contrib.messages`, drawn by the shell.
- Staff pages — step 4: Django's admin.
- The "Badge earned" type — step 3: `generic_notifications.types.NotificationType` and
  `send_notification` (django-generic-notifications, installed with the notifications extra).
- The activity entry — step 3: `actstream.action.send` and `actstream.registry.register`
  (django-activity-stream, installed with the activity extra).
- Counting people who hold a badge — step 4: the ORM's `Count("user", distinct=True)` for the
  repair, and `F()` for the increment.
- A command that reports what it changed — step 4: `BaseCommand`.
- Tier names and colours for tiers that set none — step 7: nothing in the repo or its packages
  names a ladder of tiers; one small function.
- One person's earned badges, in progress and featured, gathered for three screens — step 7:
  nothing gathers awards by badge; the shared `PersonBadges` of the prototype's hand-over.
- The setting with its defaults, the result of a check, the template tag that gathers a person's badges,
  the choice table of the choice view and the admin's badge-and-tier field — step 7 each: the package
  reads no setting of its own today (the only `getattr(settings, …)` is the icons check), Django and
  the installed packages have no equivalent, and each is a few lines.
