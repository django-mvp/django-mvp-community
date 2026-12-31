# Implementation Plan — 006 Badges people earn, with tiers and progress

**Branch**: `006-badges` · **Spec**: [spec.md](spec.md) · **Research**: [research.md](research.md) · **Decisions**: [decisions.md](decisions.md)

## Summary

Badges are a Django app of their own, `mvp_community.contrib.badges`, with three models (`Badge`,
`Award`, `Progress`), one migration, and a `badges` extra that adds no packages. A developer defines
a badge as a class in an app's `badges.py`; a checker measures a person against it and stores awards
under database constraints that make a second copy impossible. The Badges page joins the Account
Center, the page of every badge is a view the project mounts, one component places a person's
featured badges on the project's own profile page, the admin awards and takes back by hand, and the
notifications and activity extras each get an integration module that reacts to the app's
`badge_awarded` signal. The prototype's templates and ten components are the starting point; its
Python is evidence and is rebuilt test-first.

## Technical Context

- Python 3.12+, Django 5.2 to 6.1, django-mvp, daisy-cotton, Alpine (on every django-mvp page).
- **No new dependencies.** The `badges` extra is `badges = []`.
- New app label `mvp_community_badges`, tables prefixed accordingly. One migration (`0001_initial`),
  squashed at the end if more than one is written.
- The person is `AUTH_USER_MODEL`; the object an award is for is stored as `ContentType` plus a text
  key, so a model keyed by UUID works on both sides.
- No task queue: checks run in the request, the signal receiver or the command that asks for them.

## Constitution Check

- **Articles II, III (simplicity, anti-abstraction)**: one checker class, one registry, one
  people-gathering class used by three screens (the second and third uses are in this feature's own
  stories). No base classes beyond Django's, no settings beyond the one the spec names.
- **Article V (security)**: the choice view requires sign-in and POST, applies only to the signed-in
  person's own awards, and answers the same way for a badge that does not exist, one turned off and
  one the person does not hold, so it cannot be used to discover a secret badge. The page of every
  badge draws a secret badge's name, description, icon and tiers only for a person who holds it.
- **Article VI (documentation)**: `docs/developer/badges.md`, linked from the README, written
  alongside each story.
- **Article VIII (i18n)**: every string in the app is marked for translation; the English catalogue
  is regenerated in the last task.
- **Articles XII, XIII (scope, extras)**: a feature no maintained package provides is its own app
  under `mvp_community.contrib`, which these articles allow. Code that imports the notifications or
  activity packages lives only in `mvp_community.integrations.notifications.badges` and
  `mvp_community.integrations.activity.badges`; the badges app imports neither, which
  `tests/test_smoke.py` proves with the app installed.
- **Rules this changes** (spec FR-034): the README, `pyproject.toml`'s description, Article XII, and
  three entries of `CONTEXT.md` are rewritten in the first story's documentation task. The
  `AGENTS.md` summary line and `docs/developer/brainstorm.md` are checked for the same sentences.
- **ADR 0001** is followed: the Badges page is built into the Account Center with its route and menu
  entry; the page of every badge is a view the project mounts.

## Design

### The app (`mvp_community/contrib/badges/`)

```
__init__.py        BadgeDefinition, Tier, register, registry, check, award, revoke
apps.py            BadgesConfig: finds each app's badges.py, connects watched models, syncs rows
                   after migrate, connects the extras' integration modules
conf.py            setting(name): MVP_COMMUNITY_BADGES with its defaults
definitions.py     Tier, TierInfo, BadgeDefinition, tier_infos
registry.py        BadgeRegistry, registry, register
models.py          Badge, Award (+ AwardQuerySet), Progress
checker.py         BadgeChecker: check, check_many, sync, sweep
signals.py         badge_awarded, badge_revoked
people.py          PersonBadges, EarnedBadge, BadgeInProgress
views.py urls.py   AccountBadgesView, AwardChoiceView, BadgeListView
menus.py           the Account Center entry
admin.py           BadgeAdmin, AwardAdmin, ProgressAdmin
management/commands/badges_sweep.py
templatetags/mvp_community_badges.py
templates/         the two page templates and the ten components
migrations/0001_initial.py
```

### Definitions (`definitions.py`, `registry.py`) — US1

`Tier(threshold, name="", variant="")`, `TierInfo` (a tier as a page draws it: `number`,
`threshold`, `name`, `variant`, `only`, and a `shown` property that is true when the badge has more
than one tier, so a template tests one thing), `BadgeDefinition` with the class attributes of the
spec (`slug`, `name`, `description`, `icon`, `tiers`, `secret`, `per_object`, `revocable`, `watches`)
and `measure(user)` / `objects(user)`. `get_tiers()` sorts by threshold and fills names ("Tier 2")
and ladder colours from the top down; a single tier is "primary". `users_for(instance)` follows the
`watches` path (`"author"`, `"post__author"`) and returns the people the object is about.

`registry.register` raises `ImproperlyConfigured` naming the class for an empty slug and naming the
slug for a duplicate; `apps.ready()` runs `autodiscover_modules("badges")`. A duplicate raised
there stops the project starting, as scenario 15 requires.

### Models (`models.py`) — US1

- **`Badge`**: `slug` (unique), `origin` (code or admin), `name`, `description`, `icon`, `enabled`
  (indexed), `secret`, `award_count` (not editable), `created`. Properties `definition` (the
  registry entry, for a code badge), `display_name`, `display_description`, `display_icon`, `tiers`,
  `per_object`, and `tier(number)`. A code badge whose definition left the code reads its name and
  description from the row.
- **`Award`**: `user`, `badge`, `tier`, `content_type` + `object_id` (`str(obj.pk)`, text, up to 64, so the generic prefetch matches a UUID key) with
  `earned_for` as a `GenericForeignKey`, `awarded_at` (indexed), `awarded_by` (`on_delete=SET_NULL`), **`by_hand`**,
  `featured`, `hidden`. Constraints: unique (user, badge, tier) where `object_id` is null; unique
  (user, badge, tier, content_type, object_id) where it is not. Index (user, featured).
  - **`by_hand` is a field of its own**, not "`awarded_by` is set" (decision D1 of this plan): a
    staff member's account can be deleted, which sets `awarded_by` to null, and the award must
    still never be taken back by a check or the sweep.
- **`Progress`**: `user`, `badge`, `value`, `updated`; unique (user, badge).
- **`AwardQuerySet`** carries every way an award is given or taken, so the checker, `badges.award`
  and the admin share one path:
  - `grant(user, badge, tier=1, obj=None, by=None, backfill=False)` creates the award inside
    `transaction.atomic()` and returns `None` on `IntegrityError`. A new tier copies `featured` and
    `hidden` from the person's highest earlier tier (FR-015). On success it increments
    `Badge.award_count` with `F()` **only when this is the person's first award of the badge** (the
    "earlier" lookup it already makes), and sends `badge_awarded` with `transaction.on_commit`. `by`
    set means `by_hand=True`.
  - `revoke()` deletes the awards, sends `badge_revoked` for each (the award passed to receivers
    still carries its user and badge), and recounts each affected badge once.
  - `shown()` returns awards of enabled badges that are not hidden.
- `Badge.recount()` stores `Count("awards__user", distinct=True)`; the sweep recounts every badge
  with one annotated query.

### Rows follow the code (`checker.py`, `apps.py`) — US1

`BadgeChecker.sync()` makes a row for each definition and updates `origin`, `name`, `description`,
`icon` and `secret` where the code differs. It runs from a `post_migrate` receiver connected for the
badges app and at the start of the sweep. **The receiver returns early when the migration state it is
given has no `mvp_community_badges.Badge`, or the router does not allow migrating it**, as Django's
contenttypes receiver does, so `migrate mvp_community_badges zero` works. `check_many` reads the rows
of the badges it checks in one query and skips a definition that has no row yet: a badge added to the
code gets its row at the next `migrate` or `badges_sweep`, which the documentation says. A badge's `enabled` is always read from the row and never cached.

### Checking (`checker.py`) — US1

`badges.check(user, slugs=None)` calls `BadgeChecker().check(user, definitions)`, which is
`check_many([user], …)`: one code path for one person and for a sweep chunk. For a chunk it reads
the held awards and the progress rows of the whole chunk in two queries, then for each person and
each enabled definition:

- **Tiers**: `value = max(int(measure(user)), 0)`; every tier whose threshold is reached and which
  the person does not hold is granted (all of them, each its own award); progress is stored when it
  changed. A revocable badge takes back the awards of tiers no longer reached, **other than awards
  with `by_hand=True`**.
- **Per object**: `objects(user)` is read; an award is granted for each object not already held
  (one `ContentType` lookup per model, cached for the call); progress is the number of objects; a
  revocable badge takes back the person's awards of it whose object is not returned any more, **other
  than hand awards**, selected by one query that excludes the (content type, id) pairs still
  returned and passed to `AwardQuerySet.revoke()`, so only the awards taken back are loaded and each
  gets `badge_revoked`.
- A person with no key, or not signed in, is skipped; a disabled badge is skipped (neither awarded
  nor taken back).
- `CheckResult` carries `awarded` (the new awards) and `revoked` (a count) and `badges.check`
  returns it.

A hand award of a tier the measure later reaches is not created a second time (the constraint
holds) and stays `by_hand`: `grant` returns `None` for it.

### Public functions (`__init__.py`) — US1

`check`, `award(user, badge, by, obj=None, tier=1)` (`badge` is a `Badge` or a slug; `by` is
required, and the award is `by_hand`; returns the award or `None`), `revoke(awards)`. Importing the
package has no side effect beyond defining names.

### Watched models (`apps.py`) — US1

One `post_save` and one `post_delete` receiver, connected in `ready()` with no sender, which returns at once for a model no badge watches (`registry.watching(sender)` is empty), so a registry swapped in by a test watches what it defines. It collects the people each saved or deleted object is about from every definition that watches
that model, and schedules one `transaction.on_commit` that checks each person against those
definitions only. A rolled-back change never reaches `on_commit`; a path that leads nowhere
(`None`) yields nobody.

### The sweep (`management/commands/badges_sweep.py`) — US1

Syncs the rows, walks people with `iterator(chunk_size=…)` in chunks of 500, calls
`check_many(chunk, backfill=True)`, recounts every badge, and prints `Awarded N, took back M.`;
`-v 2` prints a line per chunk. A second run adds and takes back nothing and changes no count (the
increment and recount only move on real changes; progress is written only when it differs).

### Shared pieces (`people.py`, `definitions.py`, `conf.py`) — US1

- **`conf.setting(name)`** reads `MVP_COMMUNITY_BADGES` over its defaults (`featured_limit` 3,
  `list_url` `"badges"`).
- **`PersonBadges(user)`**: `earned` (one `EarnedBadge` per enabled badge held, newest first, built
  from one query with `select_related`; the objects of a per-object badge are fetched by
  `prefetch_related("earned_for")`, which costs one query per distinct model, not per object),
  `featured(viewer)` (earned, featured and not hidden; **a secret badge is left out unless the viewer is the person or holds that badge themselves**, decided in Python with at most one query for the viewer's held secret badges and none when no featured badge is secret), `featured_limit`, `can_feature_more`,
  `in_progress` (enabled, not secret, not per-object, value above zero, no tier held, closest
  first) and `top_tiers` (one aggregate query for the person's highest tier per badge, independent
  of `earned`, so the page of every badge does not load the person's awards). A user with no key
  gets empty results with no query.
- **The template tag** `person_badges` (US4) takes the context, reads the viewer from `request.user`, and returns a `PersonBadges`; the featured component asks it for `featured(viewer)`. The shared `badge` component draws what it is given and knows nothing of viewers; the lock for a secret badge is drawn only by `card`, where the viewer's holdings are already in context.

### The Badges page and its choices (`views.py`, `urls.py`, `menus.py`) — US2

`AccountBadgesView` (`LoginRequiredMixin`, `MVPTemplateView`) puts `mine` and the route name from `list_url` in the context; the template links with `{% url name as … %}`, which draws nothing when the name does not resolve.
`AwardChoiceView` accepts POST only. A table maps `(choice, on)` to the update and the message:
feature on (refused at the limit with a warning), feature off, hide on (also stops featuring), hide
off. A choice names `feature` or `hide`; anything else is a 404 (the URL pattern is restricted to
the two). A badge that does not exist, is turned off or is not held answers the same way: redirect
to the Badges page with one warning message, nothing changed. The redirect carries the badge's anchor
on success. URLs sit behind the namespace `mvp_community_badges` (`mine`, `choice`). The menu entry
is added to the package's "Community" group from `ready()`, so it follows the installed app; the
overview card is one line in `mvp_community/templates/mvp/account/overview.html`, drawn when
`{% url "mvp_community_badges:mine" as … %}` resolves.

### The page of every badge (`views.py`) — US3

`BadgeListView(MVPListView)`: `Badge.objects.filter(enabled=True)` ordered by `-award_count`, `slug`;
`paginate_by = 30`; `get_context_data` adds `held`, a `{badge_pk: TierInfo}` map from
`PersonBadges(user).top_tiers` (empty for a signed-out viewer), and the link to the person's Badges
page when the app's URLs are included. Options pass through `as_view()`. A secret badge the viewer
does not hold is drawn by the card component with only a lock, the words "Secret badge" and its
count, and its card carries no id or anchor made from the slug.

### The components (`templates/cotton/mvp_community/badges/`) — US1 builds five, the rest by story

`medal`, `tier`, `badge`, `list`, `progress` (US1, shared); `account_card`, `award_row`,
`progress_row` (US2); `card` (US3); `featured` (US4). Each is one file, replaceable by overriding
it. The prototype's files are the starting point. Fixed rules: a tier is shown with its name; a
medal is decorative (`aria-hidden`) with the badge's name as text beside it; progress shows its
numbers as text; each row action is a submit button whose `form` attribute points at one hidden
form per row, the choice being on the button (`name="on" value="1"`).

### The admin (`admin.py`) — US5

- `BadgeAdmin`: a code badge shows `display_name`, `slug`, a tiers line and `secret` read-only, `enabled`
  editable; it cannot be deleted while `definition` exists; a code badge whose definition left the
  code can be turned off or deleted (deleting removes its awards). An admin badge has editable
  name, slug (filled from the name), description, icon, secret and enabled.
- `AwardAdmin`: the add form asks for a person and **one choice of badge and tier** (an option per
  tier for a badge with more than one, grouped under the badge, the first tier first), for every
  enabled badge, code badges included; it refuses a tier the person holds. Saving goes through
  `Award.objects.grant(..., by=request.user)`, so the count, the signal and `by_hand` are the same
  as `badges.award`; `save_model` copies the new award's key onto the form's instance (`clean` already
  refuses a held tier, so `None` arises only in a race, reported as the same form error). The admin
  offers no object, so a hand award of a once-per-object badge stores none: it counts as one award
  with no object, in `times` on the Badges page, listing no object. An existing award is read-only. Deleting one or many goes through
  `AwardQuerySet.revoke()`.
- `ProgressAdmin`: read-only (no add, change or delete permission), filtered by badge.

### Integrations — US6

`mvp_community/integrations/notifications/badges.py` registers the "Badge earned" type and a
`badge_awarded` receiver that sends one notification to the earner unless `backfill`;
`mvp_community/integrations/activity/badges.py` registers `Badge` with activity (never `Award`: registration adds a relation that would delete entries when an award is taken back, against FR-030) and writes one entry
unless `backfill` or the badge is secret. `BadgesConfig.ready()` imports each only when its package
is installed, so the badges app itself imports neither.

### The demo — US1 to US4

- US1: `demo.Post` and `demo.Comment` (the things the demo's badges measure) with a migration, the
  demo's badge definitions in `demo/badges.py`, the badge icon names in the demo's `EASY_ICONS`,
  `MVP_COMMUNITY_BADGES` and the app in `INSTALLED_APPS`.
- US2: the app's URLs included, the demo's Posts page and the `seed_badges` command that makes the
  states the look check needs (a person with every state, a person with nothing, a staff person).
- US3: the page of every badge mounted at `badges/`, named `badges`, with a lead line.
- US4: the featured component on the demo's person page.

## Tests

Mirror the source tree under `tests/test_contrib/test_badges/` (`test_definitions.py`,
`test_registry.py`, `test_models.py`, `test_checker.py`, `test_watching.py`, `test_sweep.py`,
`test_people.py`, `test_views.py`, `test_admin.py`, `test_menus.py`), integrations under
`tests/test_integrations/test_notifications/test_badges.py` and
`tests/test_integrations/test_activity/test_badges.py`, component tests in
`tests/test_templates/test_badges_components.py`, template overrides under
`tests/templates/overrides/`. Registry state is isolated per test by a fixture in `tests/conftest.py` that swaps in an empty registry, calls `sync()` for the badges a test defines and deletes the rows inside the test's transaction; no test depends on the demo's badge definitions. What is tested, by scenario, follows the
spec's acceptance scenarios; the following need more than an ordinary test:

1. **Races** (SC-002): two grants for the same tier — the second returns `None` and one row exists,
   asserted against the constraint directly with `IntegrityError` paths exercised.
2. **After commit**: watched saves and `badge_awarded` use `django_capture_on_commit_callbacks`;
   a rolled-back save runs nothing.
3. **Idempotent sweep** (SC-003): run twice, compare counts, progress and awards.
4. **Query counts** (SC-007, FR-031): `django_assert_num_queries` equal for 3 and for 30 badges on the
   Badges page and the page of every badge.
5. **Secret badges** (SC-005): rendered HTML of the page of every badge, signed out and as a person
   who does not hold it, contains none of the name, description, slug, icon name or tier names, and so does the featured component; the holder sees it in full.
6. **UUID users** (scenario 18): the `uuid_person` fixture grants, checks and features.
7. **The base install**: `tests/test_smoke.py` gains the badges app in its `INSTALLED_APPS` and
   still imports every module outside the integrations with each extra's packages blocked; a fresh
   interpreter without the app has no badge tables, no menu entry and no notification type (SC-006).
8. **Mutation pass at the end of the build**: the constraint tests, the by-hand-protection test and
   the secret-badge test each fail when their guard is removed.

## Documentation

`docs/developer/badges.md` is written story by story, in the story that introduces each public name
(documentation goes in the story, never batched at the end): US1 installing the app, defining a badge with every option, `check`,
watching models, scheduling `badges_sweep`, the signals, `award` and `revoke`, the setting, the icon
names to register, and the five shared components; US2 the Badges page and the choices; US3
`BadgeListView`; US4 the featured component and the template tag; US5 what the admin offers; US6
what the notifications and activity extras add. The README (summary, scope, extras, public surface,
link), `pyproject.toml`'s description, Article XII and its footer, three entries of `CONTEXT.md` and
the `AGENTS.md` summary line are rewritten in US1 (spec FR-034). One changelog fragment under
`changelog.d/` is written in US1 and extended by the stories. The last task regenerates the English
catalogue.

## Decisions taken in this plan

- **D1: a hand award is a field.** `Award.by_hand`, so the rule "never taken back by a check or the
  sweep" survives the deletion of the staff account (spec Clarifications, FR-006, FR-007, FR-013).
- **D2: one answer for a choice that cannot apply.** A badge the person does not hold, a badge turned
  off and a badge that does not exist all redirect to the Badges page with the same message and change
  nothing, so the view cannot be used to find a secret badge.
- **D3: the admin awards through the same path as `badges.award`.** The add form's one choice of
  badge and tier replaces the prototype's badge-only field, which could not award a second tier.
- **D4: `badges.award` requires `by`.** A hand award always records who made it.
- **D5: the shared components are built in US1**, as the prototype's hand-over assigns, so US2 to US4
  find them. The specification's traceability lists FR-025 under US4; its acceptance scenario 5
  (each component draws what it is given and is replaced by overriding one template) is tested in
  US4, against components that exist since US1.

## Story order

US1 (four dispatch groups) → US2 → US3 → US4 → US5 → US6 → the catalogue, one after another: US5 and US6 both write `docs/developer/badges.md`.
