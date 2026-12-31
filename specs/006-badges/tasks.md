# Tasks — 006 Badges people earn, with tiers and progress

**Branch**: `006-badges` · **Plan**: [plan.md](plan.md) · **Research**: [research.md](research.md) · **Spec**: [spec.md](spec.md) · **Decisions**: [decisions.md](decisions.md)

Groups run one after another. Every task with behaviour follows the red-green-refactor cycle of Article I; a task is done when its tests pass, the tree is green and the work is committed. The prototype's templates and components are the starting point for every template task; its Python is evidence and is rebuilt test-first. Documentation goes in the story that introduces the name.

## Order

US1 → US2 → US3 → US4 → US5 and US6.

---

## Phase 1: User Story 1 — A developer defines badges in code, and people earn them (P1)

Issue: https://github.com/django-mvp/django-mvp-community/issues/97. Delivers FR-001 to FR-015, FR-021 (reading the setting), FR-032 to FR-034.

### Group 1

- [ ] T001 [US1] The app, the `badges` extra and the setting

**Files**: `pyproject.toml`, `uv.lock`, `mvp_community/contrib/__init__.py`, `mvp_community/contrib/badges/__init__.py`, `mvp_community/contrib/badges/apps.py`, `mvp_community/contrib/badges/conf.py`, `demo/settings.py`, `tests/test_smoke.py`, `tests/conftest.py`, `tests/test_contrib/__init__.py`, `tests/test_contrib/test_badges/__init__.py`, `tests/test_contrib/test_badges/test_apps.py`, `tests/test_contrib/test_badges/test_conf.py`

Plan, *The app*, *Shared pieces* (`conf.setting`), *Technical Context*. The `badges` extra with no packages, the app label `mvp_community_badges`, the app in the demo's `INSTALLED_APPS` and `MVP_COMMUNITY_BADGES` in its settings. `tests/test_smoke.py` gains the badges app and `django.contrib.admin` in the settings its fresh interpreter configures, still importing every module outside the integrations with each extra's packages blocked. Scenario 19 (SC-006): a fresh interpreter that installs `generic_notifications` and leaves the badges app out has no `badge_earned` key in its registry and no badges item in the community menu group; the same check with the app added finds both (the mutation that proves the test can fail).

- [ ] T002 [US1] Badge definitions and the registry

**Files**: `mvp_community/contrib/badges/definitions.py`, `mvp_community/contrib/badges/registry.py`, `mvp_community/contrib/badges/__init__.py`, `mvp_community/contrib/badges/apps.py`, `tests/test_contrib/test_badges/test_definitions.py`, `tests/test_contrib/test_badges/test_registry.py`, `tests/conftest.py`

Plan, *Definitions*. `Tier`, `TierInfo` (with `shown`), `BadgeDefinition` and its tier names and colours, the registry and the decorator, discovery of every app's `badges.py` at start-up, `users_for`. Scenarios 4, 5 and 15, FR-002 to FR-004. A fixture in `tests/conftest.py` gives each test its own empty registry, syncs the rows of the badges it defines and rolls them back.

- [ ] T003 [US1] The models, their constraints, awarding and counting, and the rows that follow the code

**Files**: `mvp_community/contrib/badges/models.py`, `mvp_community/contrib/badges/signals.py`, `mvp_community/contrib/badges/checker.py`, `mvp_community/contrib/badges/apps.py`, `mvp_community/contrib/badges/migrations/__init__.py`, `mvp_community/contrib/badges/migrations/0001_initial.py`, `tests/test_contrib/test_badges/test_models.py`, `tests/test_contrib/test_badges/test_checker.py`, `tests/factories.py`

Plan, *Models*, *Rows follow the code*. One test calls the post-migrate receiver with a migration state that lacks the model, and `migrate mvp_community_badges zero` runs. `Badge`, `Award` with `AwardQuerySet.grant`, `revoke` and `shown`, `Progress`, the constraints, `award_count` kept by an increment on a person's first award and recounted per badge after a take-back, `BadgeChecker.sync` connected to `post_migrate`. Scenarios 1, 8 and 13; FR-005, FR-009, FR-011, FR-015.

### Group 2

- [ ] T004 [US1] Checking a person against tiered badges

**Files**: `mvp_community/contrib/badges/checker.py`, `mvp_community/contrib/badges/__init__.py`, `tests/test_contrib/test_badges/test_checker.py`

Plan, *Checking* (tiers). `badges.check(user, slugs=None)` through `check_many`, progress stored when it changed, every tier reached awarded, nothing repeated, a non-revocable badge keeps its tiers, a revocable one takes back the tiers no longer reached other than hand awards, a disabled badge untouched, an unsaved or signed-out person skipped, a negative measure read as 0, a UUID user. Scenarios 2, 3, 9, 10 (tiers), 16, 17, 18; FR-006, FR-014.

- [ ] T005 [US1] Checking a person against badges earned once per object

**Files**: `mvp_community/contrib/badges/checker.py`, `tests/test_contrib/test_badges/test_checker.py`

Plan, *Checking* (per object). One award per object returned, progress the number of objects, a revocable badge's awards for objects no longer returned selected by one query and passed to `revoke`, so only those are loaded and each gets `badge_revoked`, hand awards kept, UUID object keys. Scenarios 7, 10 (per object), 18; FR-007.

- [ ] T006 [US1] Awarding and taking back by hand, and the two signals

**Files**: `mvp_community/contrib/badges/__init__.py`, `mvp_community/contrib/badges/models.py`, `tests/test_contrib/test_badges/test_models.py`, `tests/test_contrib/test_badges/test_init.py`

Plan, *Public functions*. `badges.award(user, badge, by, obj=None, tier=1)` with `by_hand` set, nothing changed when the tier is held, `badges.revoke(awards)`, `badge_awarded` sent on commit with the award and whether the sweep found it, `badge_revoked` sent for each award taken back, a hand award never taken back by `check`. Scenarios 12 and 14; FR-012, FR-013.

### Group 3

- [ ] T007 [US1] The demo's posts, comments and badges

**Files**: `demo/models.py`, `demo/migrations/0002_post_comment.py`, `demo/badges.py`, `demo/admin.py`, `demo/settings.py`, `tests/factories.py`, `tests/test_demo.py`

Plan, *The demo* (US1). `Post` and `Comment`, the demo's badge definitions over them (a tiered writer, a commenter that watches comments, a secret one, a per-object one for popular posts, a revocable one), the icon names in the demo's `EASY_ICONS`. The prototype's `demo/badges.py` and `demo/models.py` are the evidence. Factories for both models so later tests can watch them.

- [ ] T008 [US1] Watched models

**Files**: `mvp_community/contrib/badges/apps.py`, `mvp_community/contrib/badges/definitions.py`, `tests/test_contrib/test_badges/test_apps.py`

Plan, *Watched models*. One receiver pair on save and delete with no sender, checking after commit, nothing on rollback, nobody when the path leads nowhere. Scenario 6; FR-008.

- [ ] T009 [US1] The sweep

**Files**: `mvp_community/contrib/badges/checker.py`, `mvp_community/contrib/badges/management/__init__.py`, `mvp_community/contrib/badges/management/commands/__init__.py`, `mvp_community/contrib/badges/management/commands/badges_sweep.py`, `tests/test_contrib/test_badges/test_sweep.py`

Plan, *The sweep*. Chunked, two reads per chunk, backfilled awards marked and announced as found by the sweep, revocable badges' lapsed awards taken back other than hand awards, every count recounted, a report of what it added and took back, a second run changing nothing. Scenario 11; FR-010, FR-011; SC-003.

### Group 4

- [ ] T010 [US1] One person's badges, gathered for the pages

**Files**: `mvp_community/contrib/badges/people.py`, `tests/test_contrib/test_badges/test_people.py`

Plan, *Shared pieces* (`PersonBadges`). `EarnedBadge`, `BadgeInProgress`, `PersonBadges` with `earned`, `featured`, `can_feature_more`, `in_progress` and `top_tiers`, a fixed number of queries however many badges, awards and objects, nothing queried for a person with no key.

- [ ] T011 [US1] The five shared components

**Files**: `mvp_community/contrib/badges/templates/cotton/mvp_community/badges/medal.html`, `mvp_community/contrib/badges/templates/cotton/mvp_community/badges/tier.html`, `mvp_community/contrib/badges/templates/cotton/mvp_community/badges/badge.html`, `mvp_community/contrib/badges/templates/cotton/mvp_community/badges/list.html`, `mvp_community/contrib/badges/templates/cotton/mvp_community/badges/progress.html`, `tests/test_templates/test_badges_components.py`

Plan, *The components*. A badge's picture, a tier, one badge, a list of badges and progress toward a tier, each starting from the prototype's file. Tests assert what a consumer depends on: the element and attributes each draws, that a tier is shown with its name, that progress shows its numbers as text. FR-003, FR-025 (part), FR-032.

- [ ] T012 [US1] The developer documentation, the README and the rewritten rules

**Files**: `docs/developer/badges.md`, `README.md`, `pyproject.toml`, `CONSTITUTION.md`, `CONTEXT.md`, `AGENTS.md`, `changelog.d/20261231_badges.md`

Plan, *Documentation*, and the spec's *Rules this changes* (FR-034): the seven rewrites, each as quoted there, and the same summary line in `AGENTS.md`. A new `docs/developer/badges.md` covering installing the app and the extra and including its URLs, defining a badge with every option, `check`, watching models, scheduling `badges_sweep`, the signals, `award` and `revoke`, the setting, the icon names the project registers, and the five components with their attributes. The README names the app among the extras and its public surface and links the page. Every example runs against the branch. One changelog fragment under *Added*.

---

## Phase 2: User Story 2 — A person sees their badges and chooses which show on their profile (P1)

Issue: https://github.com/django-mvp/django-mvp-community/issues/98. Delivers FR-014, FR-016 to FR-021, FR-023, FR-031.

### Group 5

- [ ] T013 [US2] The Badges page, its menu entry and the overview card

**Files**: `mvp_community/contrib/badges/views.py`, `mvp_community/contrib/badges/urls.py`, `mvp_community/contrib/badges/menus.py`, `mvp_community/contrib/badges/apps.py`, `mvp_community/contrib/badges/templates/mvp_community/badges/account.html`, `mvp_community/contrib/badges/templates/cotton/mvp_community/badges/award_row.html`, `mvp_community/contrib/badges/templates/cotton/mvp_community/badges/progress_row.html`, `mvp_community/contrib/badges/templates/cotton/mvp_community/badges/account_card.html`, `mvp_community/templates/mvp/account/overview.html`, `demo/urls.py`, `tests/test_contrib/test_badges/test_views.py`, `tests/test_contrib/test_badges/test_menus.py`, `tests/templates/overrides/**`

Plan, *The Badges page and its choices*. One override test for the page template, in the shape of the existing overrides. `AccountBadgesView` for signed-in people, earned badges newest first with their highest tier, date, maker, objects and next tier, in-progress badges closest first, the empty state, the link to the page of every badge only when `list_url` resolves, the Account Center entry in the package's group (following the installed app) and the overview card (following the included URLs). Queries equal for 3 and for 30 badges. Scenarios 1 to 7, 13 to 15; FR-014, FR-016 to FR-019, FR-021, FR-031.

- [ ] T014 [US2] Featuring and hiding a badge

**Files**: `mvp_community/contrib/badges/views.py`, `mvp_community/contrib/badges/urls.py`, `mvp_community/contrib/badges/templates/cotton/mvp_community/badges/award_row.html`, `tests/test_contrib/test_badges/test_views.py`

Plan, *The Badges page and its choices*. `AwardChoiceView`, POST only, a table from choice to update and message, the limit from `MVP_COMMUNITY_BADGES["featured_limit"]`, hiding stops featuring and featuring stops hiding, a choice applies to every award of the badge, one answer for a badge that is not held, turned off or does not exist, nothing changes by GET or for a person not signed in, a flash message by level. Scenarios 8 to 13; FR-020.

### Group 6

- [ ] T015 [US2] The demo's Posts page and the seed for every state of the Badges page

**Files**: `demo/views.py`, `demo/urls.py`, `demo/menus.py`, `demo/templates/demo/posts.html`, `demo/management/commands/seed_badges.py`, `tests/test_demo.py`

Plan, *The demo* (US2). A Posts page where a signed-in person writes a post (which the writer badge watches), and `seed_badges`, which refuses to run unless `DEBUG` is on, like the other seeds: a person with every state (earned at several tiers, two featured, one hidden, one secret earned, a per-object badge earned three times, one awarded by hand, three in progress), a person with nothing earned, and staff. The prototype's `seed_badges_prototype` is the evidence; the seed must be quick.

- [ ] T016 [US2] Documentation of the Badges page and its choices

**Files**: `docs/developer/badges.md`, `changelog.d/20261231_badges.md`

The Badges page, its route and namespace, the menu entry and the card, the choices and the limit, the `list_url` link.

---

## Phase 3: User Story 3 — Anyone browses every badge and how many people earned it (P2)

Issue: https://github.com/django-mvp/django-mvp-community/issues/99. Delivers FR-021 to FR-023, FR-031, FR-032.

### Group 7

- [ ] T017 [US3] The page of every badge

**Files**: `mvp_community/contrib/badges/views.py`, `mvp_community/contrib/badges/templates/mvp_community/badges/list.html`, `mvp_community/contrib/badges/templates/cotton/mvp_community/badges/card.html`, `demo/urls.py`, `tests/test_contrib/test_badges/test_views.py`, `tests/test_templates/test_badges_components.py`, `tests/templates/overrides/**`

Plan, *The page of every badge*. One override test for the page template. A locked card carries no id or anchor from the slug, and the secret-badge test asserts the slug is absent too. `BadgeListView` for anyone, enabled badges only, most people first then slug, paged, with tiers and thresholds when a badge has more than one, the viewer's highest tier and which tiers they have reached, a secret badge the viewer does not hold shown only as a secret badge with its count (its name, description, slug, icon and tiers absent from the page), the empty state, the link to the viewer's Badges page when the URLs are included, options passed through `as_view()`, queries equal for 3 and for 30 badges. Scenarios 1 to 10; FR-022, FR-023, FR-031; SC-005, SC-007.

- [ ] T018 [US3] Documentation of the page of every badge

**Files**: `docs/developer/badges.md`, `changelog.d/20261231_badges.md`

Mounting `BadgeListView`, its options, naming the route in `list_url`, what a secret badge shows.

---

## Phase 4: User Story 4 — A developer shows a person's featured badges on the project's profile page (P2)

Issue: https://github.com/django-mvp/django-mvp-community/issues/100. Delivers FR-024, FR-025, FR-032.

### Group 8

- [ ] T019 [US4] The featured badges component and the template tag

**Files**: `mvp_community/contrib/badges/templates/cotton/mvp_community/badges/featured.html`, `mvp_community/contrib/badges/templatetags/__init__.py`, `mvp_community/contrib/badges/templatetags/mvp_community_badges.py`, `demo/templates/demo/followable.html`, `tests/test_contrib/test_badges/test_templatetags.py`, `tests/test_templates/test_badges_components.py`, `tests/templates/overrides/**`

Plan, *The components*. `person_badges` and `mvp_community.badges.featured`: a person's featured badges that are not hidden and not turned off with their highest tier and the number of times for a per-object badge, a secret badge left out for a viewer who is not the person and does not hold it (name, description, slug and icon name absent from the output, present for the holder), nothing for a person who features none, on their own profile a link to their Badges page to choose or change. The demo's person page places it. Scenarios 1 to 4; FR-024. Scenario 5, FR-025, FR-032: each of the ten components is replaced by a test template overriding that one file and the page that draws it uses the override.

- [ ] T020 [US4] Documentation of the featured component and the template tag

**Files**: `docs/developer/badges.md`, `changelog.d/20261231_badges.md`

Placing the component, its attributes, the template tag, replacing a component.

---

## Phase 5: User Story 5 — Staff create badges and award or take them back by hand in the admin (P2)

Issue: https://github.com/django-mvp/django-mvp-community/issues/101. Delivers FR-011, FR-012, FR-026, FR-027.

### Group 9

- [ ] T021 [US5] Badges in the admin

**Files**: `mvp_community/contrib/badges/admin.py`, `tests/test_contrib/test_badges/test_admin.py`

Plan, *The admin* (`BadgeAdmin`). Staff create a badge with a name, a slug filled from it, a description, an icon, secret and enabled; a code badge shows name, slug, tiers and secret from the code read-only, can be turned on or off, cannot be deleted while defined in code; one whose definition left the code can be turned off or deleted with its awards. Scenarios 1, 10, 11; FR-026, FR-027.

- [ ] T022 [US5] Awarding and taking back by hand in the admin, and progress read-only

**Files**: `mvp_community/contrib/badges/admin.py`, `tests/test_contrib/test_badges/test_admin.py`

Plan, *The admin* (`AwardAdmin`, `ProgressAdmin`), decision D3. The add form's one choice of badge and tier over every enabled badge, code badges included; refused when the person holds the tier; saved through `grant` so the count and the signal match `badges.award`, the award having `by_hand` set and `awarded_by` the staff member (how checks and the sweep treat hand awards is tested once, in the checker and sweep tests); existing awards read-only; taking back one or many through `revoke` with `badge_revoked` for each; a code badge's award taken back is earned again at the next check; progress read-only, never deletable, and filterable. Scenarios 2 to 4, 6 to 9, 12; FR-011, FR-012, FR-026, FR-027.

- [ ] T023 [US5] Documentation of what the admin offers

**Files**: `docs/developer/badges.md`, `changelog.d/20261231_badges.md`

What staff can do, what a code badge locks, taking back an award that still applies.

---

## Phase 6: User Story 6 — A person is told when they earn a badge (P2)

Issue: https://github.com/django-mvp/django-mvp-community/issues/102. Delivers FR-023, FR-028 to FR-030.

### Group 10

- [ ] T024 [US6] The "Badge earned" notification

**Files**: `mvp_community/integrations/notifications/badges.py`, `mvp_community/contrib/badges/apps.py`, `tests/test_integrations/test_notifications/test_badges.py`

Plan, *Integrations*. The type, listed on the preferences page and switchable per channel, one notification for each award earned other than those the sweep finds (a secret badge included), naming the badge and its tier when it has more than one and linking to the Badges page, nothing for a person who turned it off, nothing when a badge is taken back. Scenarios 1 to 4, 5 (notification), 7, 8; FR-028, FR-030.

- [ ] T025 [US6] The activity entry for earning a badge

**Files**: `mvp_community/integrations/activity/badges.py`, `mvp_community/contrib/badges/apps.py`, `tests/test_integrations/test_activity/test_badges.py`

Plan, *Integrations*. One entry for each award earned other than those the sweep finds and those of a secret badge, naming the badge in plain text and its tier when it has more than one, appearing in feeds like any entry; nothing removed when an award is taken back; the badges app imports neither package. Scenarios 4 to 8; FR-023, FR-029, FR-030.

- [ ] T026 [US6] Documentation of what notifications and activity add

**Files**: `docs/developer/badges.md`, `docs/developer/notifications.md`, `docs/developer/activity.md`, `changelog.d/20261231_badges.md`

The "Badge earned" type and the activity entry, what the sweep and secret badges leave out.

### Group 11 (after Groups 9 and 10)

- [ ] T027 [US6] The English catalogue

**Files**: `mvp_community/locale/en/LC_MESSAGES/django.po`

Regenerated the way the repository does it, once every string is final, so each string the app shows is in it. FR-032.

---

## Fixes found after the first build

### Group 12

Each task closes a gap found by breaking the code once and finding every test still green. A new test is done when it goes red under that break and green with the code restored.

- [ ] T028 [US3] The secret-badge page test also asserts the badge's icon is absent

**Files**: `tests/test_contrib/test_badges/test_views.py`

A locked card drawing the secret badge's own icon passes the page-level test today, because it only looks for text that never appears in the markup. Assert the badge's registered icon name and the classes it renders to are absent for a signed-out viewer and for a person who does not hold it, and present for the holder.

- [ ] T029 [US1] Tests for a new tier's choices, for what a saved object checks, and for the sweep's counts

**Files**: `tests/test_contrib/test_badges/test_models.py`, `tests/test_contrib/test_badges/test_apps.py`, `tests/test_contrib/test_badges/test_management/test_commands/test_badges_sweep.py`

A new tier copies featured and hidden from the same badge only, never from another badge the person holds; a saved or deleted watched object checks only the badges that watch its model; a fixture load (a raw save) checks nobody; the sweep writes no count that is already right and hands each chunk's real awarded and taken-back numbers to its progress report.

- [ ] T030 [US2] Tests for the choices at the limit, the one answer, the route and the query count

**Files**: `tests/test_contrib/test_badges/test_views.py`

A person at the featured limit can still stop featuring a badge; a badge that does not exist, is turned off or is not held gets the same message text as each other, not only the same level; the choice route matches only `…/feature/` and `…/hide/` and no longer or prefixed path; the Badges page runs the same number of queries for badges of which some were awarded by hand.

- [ ] T031 [US1] Progress carries its accessible label

**Files**: `tests/test_templates/test_badges_components.py`

The progress element's accessible label names the badge's number and its threshold; a test fails when it is empty.

- [ ] T032 [US5] The progress admin's delete permission when no page is being resolved

**Files**: `tests/test_contrib/test_badges/test_admin.py`

Asking `ProgressAdmin.has_delete_permission` with a request that has no resolved URL answers as the guard says, so the guard is exercised.

- [ ] T033 [US1] Remove two redundant lines

**Files**: `mvp_community/contrib/badges/checker.py`, `mvp_community/contrib/badges/apps.py`

The pre-check in `check_objects` that decides whether to run the lapse query repeats what the query's own filters decide, and the `menus` import in `ready()` repeats the menu discovery. Remove both without changing behaviour; every existing test stays green.

## Fixes found by checking the finished work

### Group 13

- [ ] T034 [US6] A badge cannot be followed

**Files**: `mvp_community/integrations/activity/urls.py`, `mvp_community/integrations/activity/views.py`, `mvp_community/integrations/activity/badges.py`, `tests/test_integrations/test_activity/test_badges.py`

Registering `Badge` with the activity package, so an entry can name it, also let any signed-in person follow any badge by its number through the follow routes the activity extra mounts, reading the name of a secret or turned-off badge on their Following page and publishing it in a "started following" entry. The follow routes and the follow control answer 404 for a model the badges integration marks as not followable; no follow and no entry is stored.

- [ ] T035 [US2] A held badge with no stored progress shows 0

**Files**: `mvp_community/contrib/badges/people.py`, `docs/developer/badges.md`, `tests/test_contrib/test_badges/test_people.py`, `tests/test_contrib/test_badges/test_views.py`

`EarnedBadge.value` is 0, not `None`, for a person with no progress row (a hand-awarded first tier), so the progress shows "0 of 10", never "None of 10". The documentation says 0.

- [ ] T036 [US1] A turned-off badge cannot be awarded by hand from code

**Files**: `mvp_community/contrib/badges/__init__.py`, `docs/developer/badges.md`, `specs/006-badges/spec.md`, `tests/test_contrib/test_badges/test_init.py`

`badges.award` returns `None` and stores and sends nothing for a badge turned off, as a check does and as the admin's form does. The first story's scenario 14 reads "any enabled badge", as the fourteenth requirement does.

- [ ] T037 [US1] A badge definition that does not fit its row is refused at start-up

**Files**: `mvp_community/contrib/badges/registry.py`, `tests/test_contrib/test_badges/test_registry.py`

Registering a definition whose slug is not a valid slug of at most the slug column's length, or whose name, description or icon is longer than its column, raises `ImproperlyConfigured` naming the class, read from the model's fields at registration.

- [ ] T038 [US5] The admin refuses an icon the site has not registered

**Files**: `mvp_community/contrib/badges/admin.py`, `tests/test_contrib/test_badges/test_admin.py`

Adding or changing a badge made in the admin with an icon name the site's icon settings cannot resolve re-renders the form with an error on the icon field and stores nothing, since the pages would otherwise raise when drawing it.

- [ ] T039 [US1] A badge row staff made is not rewritten by a code badge with the same slug

**Files**: `mvp_community/contrib/badges/checker.py`, `tests/test_contrib/test_badges/test_checker.py`

When a badge defined in code has the slug of a row made in the admin, syncing leaves that row's origin, name, description and secret setting as they are and logs a warning naming the slug; the code badge is then not checked for that slug.

- [ ] T040 [US2] Featuring up to the limit holds when two requests arrive at once

**Files**: `mvp_community/contrib/badges/views.py`, `tests/test_contrib/test_badges/test_views.py`

The count of featured badges and the update that features one happen under one transaction that locks the person's awards, so a second request counts after the first has committed.

- [ ] T041 [US1] The count of people moves once for a person's first awards arriving together

**Files**: `mvp_community/contrib/badges/models.py`, `tests/test_contrib/test_badges/test_models.py`

When two awards of different tiers of one badge are given to a person who held none, at once, the badge's count of people goes up by one, not two: the increment follows counting the person's awards of the badge inside the same transaction as the create.

- [ ] T042 [US5] The awards list does not run a query per once-per-object award

**Files**: `mvp_community/contrib/badges/admin.py`, `tests/test_contrib/test_badges/test_admin.py`

The awards list prefetches what each award was earned for, so a page of once-per-object awards runs the same number of queries for 3 awards as for 30.

- [ ] T043 [US1] Documentation and comments corrected

**Files**: `docs/developer/badges.md`, `README.md`, `mvp_community/contrib/badges/models.py`, `mvp_community/contrib/badges/admin.py`

The icon table and example name `people`, the icon the page of every badge draws from django-mvp's pack; the README names `BadgeListView`, the URLs, the `person_badges` tag and the other components; the notifications section says a notification's subject is fixed in the language of the request that earned it; the documentation and the `secret` field's help text say that making a badge secret leaves earlier activity entries naming it; the `award_count` field carries a comment recording that it is not indexed on purpose.

- [ ] T044 [US1] Every model field is tested for its help text, and the repeated test helper is shared

**Files**: `tests/test_contrib/test_badges/test_models.py`, `tests/conftest.py`, `tests/test_contrib/test_badges/test_checker.py`, `tests/test_contrib/test_badges/test_admin.py`, `tests/test_contrib/test_badges/test_management/test_commands/test_badges_sweep.py`

One test walks the concrete fields of the badges models and fails when any lacks help text or an explicit verbose name. The `heard` helper defined four times lives in `tests/conftest.py` as a fixture.

- [ ] T045 [US1] Specification files read as a contributor would write them

**Files**: `specs/006-badges/tasks.md`, `specs/006-badges/decisions.md`, `specs/006-badges/plan.md`, `specs/006-badges/research.md`

Two section headings and one phrase in these files describe how the feature was built, not what it is. The headings say what their sections hold ("Fixes found after the first build", "Decided while planning"), and the phrase about how the work was split into groups is dropped. Any other wording of that kind in the files this feature adds is reworded to say what the thing is.
