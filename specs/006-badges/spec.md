# Feature Specification: Badges people earn, with tiers and progress

**Feature Branch**: `006-badges`

**Created**: 2026-12-31

**Status**: Draft

**Serves**: G10, a project can award people badges for what they do, with tiers and progress
toward the next one. This feature delivers it. G2, each feature is installed on its own: badges
are an app a project adds on its own, so a project without it gets no tables. G3, any page or
component can be changed by overriding one template.

**Roadmap**: R10, badges

**Issue**: #93

**Prototype**: yes, built on the `prototype-badges` branch and agreed before this specification
was written. Its screens are the starting point for the build, not a target it is measured
against.

**Input**: A project can award people badges for what they do, so they come back and take part. A
developer defines each badge in code, in an app's `badges.py`, with one measure checked against
the thresholds of its tiers (for example 1, 10 and 100 posts). One-off badges, badges with progress
and milestone ladders are all that one shape, and a badge can be earned once per object, kept
secret until earned, and set to be taken away when it no longer applies. Badges are checked when
the project asks, when a model the badge watches is saved or deleted, and by a scheduled command
that fills in past awards, takes away what no longer applies and repairs the counts. People see
what they have earned and how close they are to each next tier on a Badges page in the Account
Center, and choose which badges to feature on their profile or hide. Anyone can browse every badge
and see how many people earned it, on a page the project mounts where it likes. A project shows a
person's featured badges on its own profile page. Staff create badges and award or take back
badges by hand in the admin. When the notifications or activity features are installed, earning a
badge sends a "Badge earned" notification that people can turn off and adds an activity entry.

## Clarifications

### Session 2026-12-31

- Q: A person whose measure jumps past several thresholds at once, such as from 0 to 120 posts on
  a 1, 10 and 100 ladder: do they get the top tier only, or every tier? → A: Every tier reached,
  each as its own award dated now, and each announced like any award. Tiers are levels a person
  passes through, and the Badges page and the page of every badge both show which tiers a person
  holds.
- Q: What happens to a person's awards when staff turn a badge off? → A: They are kept and shown
  nowhere, and the badge is no longer checked, awarded or taken back.
  Turning it on again shows them again and checks it again.
- Q: Can staff award a badge defined in code by hand in the admin? → A: Yes. Staff can award any
  enabled badge by hand, choosing the tier when it has more than one. Its definition still comes
  from the code and cannot be changed in the admin, where it can only be turned on or off.
- Q: Can a check or the sweep take back an award made by hand? → A: No. An award made by hand is
  taken back only by staff, even on a revocable badge whose measure no longer reaches it.
- Q: Is a person notified when they earn a secret badge? → A: Yes. The notification reaches only
  them, so it reveals nothing. A secret badge never adds an activity entry, which other people can
  see.
- Q: What does taking an award back send? → A: The `badge_revoked` signal, and nothing to the
  person. Activity entries written when it was earned stay, as activity is a record of what
  happened.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - A developer defines badges in code, and people earn them (Priority: P1) — **delivered**

Delivered in https://github.com/django-mvp/django-mvp-community/pull/96

Issue: https://github.com/django-mvp/django-mvp-community/issues/97

A developer installs the badges app and writes a badge as a class in one of the project's apps'
`badges.py`: a slug, a name, a description, an icon, its tiers, and a `measure(user)` that returns
the number the tiers are checked against. The project calls `badges.check(user)` wherever
something happens that could earn one, or lets the badge watch the models it counts. A scheduled
`badges_sweep` command fills in what was missed, takes away revocable badges that no longer apply,
and repairs the counts. The project's own code can listen for `badge_awarded` and `badge_revoked`.

**Why this priority**: Nobody can earn, see or feature a badge until a project can define one.
Every other story reads what this one stores.

**Independent Test**: In a project with the app installed, define a badge with tiers at 1 and 10
that counts a person's posts, create posts for a person, call `badges.check` for them, and find
an award of the first tier, their progress stored, and the badge's count of people at one.

**Acceptance Scenarios**:

1. **Given** a badge defined in an app's `badges.py` with tiers at 1, 10 and 100, **When** the
   project starts and its migrations run, **Then** the badge is stored under its slug and enabled,
   with no change to any code outside `badges.py` beyond installing the app.
2. **Given** a person whose measure is 12, **When** the project calls `badges.check(user)`,
   **Then** the person holds the tiers at 1 and 10, their progress toward the tier at 100 is 12,
   and `check` returns the two new awards.
3. **Given** a person who already holds every tier their measure reaches, **When** `check` runs
   again, **Then** no award is added and no signal is sent.
4. **Given** a badge with a single tier at 1, **When** a person's measure reaches 1, **Then** they
   hold it, the same as any badge with tiers: a one-off badge needs nothing else.
5. **Given** a badge whose tiers set a name, **When** the badge is shown anywhere, **Then** each
   tier is shown with its name; **Given** tiers that set none, **Then** each is shown with a name
   the app gives it from its position.
6. **Given** a badge that watches a model with the path from that model to the person it is about,
   **When** an object of that model is saved or deleted and the change is committed, **Then** the
   badge is checked again for that person; **When** the change is rolled back, **Then** nothing is
   checked; **When** the path leads to no person, **Then** nobody is checked.
7. **Given** a badge earned once per object, which returns the objects a person has earned it for,
   **When** it is checked, **Then** the person holds one award for each object, never two for the
   same object, and their progress is the number of objects.
8. **Given** two checks for the same person running at the same time, **When** both find a tier
   reached, **Then** the person holds one award of that tier: the database refuses the second.
9. **Given** a badge that is not revocable and a person whose measure falls below a tier they
   hold, **When** it is checked or swept, **Then** they keep the tier.
10. **Given** a revocable badge and a person whose measure falls below a tier they hold, or a
    per-object badge that no longer returns an object they were awarded for, **When** it is
    checked or swept, **Then** that award is taken back, `badge_revoked` is sent for it, and the
    badge's count of people is updated, unless the award was made by hand, which is kept.
11. **Given** people who met a badge before it was defined, **When** `manage.py badges_sweep`
    runs, **Then** each is awarded what they reached, `badge_awarded` is sent for each award marked
    as found by the sweep, every badge's count of people is recounted, and the command reports how
    many awards it added and took back. Running it again changes nothing.
12. **Given** a new award, **When** it is stored, **Then** `badge_awarded` is sent once the change is
    committed, with the award and whether the sweep found it; **Given** an award taken back,
    **Then** `badge_revoked` is sent with it.
13. **Given** a person who featured or hid a badge, **When** they earn a higher tier of it,
    **Then** the new tier takes the same choice.
14. **Given** any enabled badge, **When** a developer calls `badges.award(user, badge, by=...)`, **Then**
    the person holds it, recorded as awarded by that person; **When** they held that tier already,
    **Then** nothing changes.
15. **Given** two badges registered with the same slug, or one with no slug, **When** the project
    starts, **Then** it fails with an error naming the problem.
16. **Given** a badge staff turned off, **When** a check or sweep runs, **Then** it is neither
    awarded nor taken back, and its existing awards are kept.
17. **Given** a person who is not signed in, or not saved, **When** `check` is called for them,
    **Then** nothing is stored and nothing is awarded.
18. **Given** a project whose user model has a UUID primary key, or a per-object badge whose
    objects have one, **When** badges are checked, **Then** they are awarded the same way.
19. **Given** a project that has not added the app to `INSTALLED_APPS`, **When** its migrations
    run, **Then** it gets no badge tables, and the rest of the package works as before.

---

### User Story 2 - A person sees their badges and chooses which show on their profile (Priority: P1) — **delivered**

Delivered in https://github.com/django-mvp/django-mvp-community/pull/96

Issue: https://github.com/django-mvp/django-mvp-community/issues/98

A signed-in person opens Badges in the Account Center. They see every badge they have earned with
its highest tier, when they earned it, who awarded it when it was awarded by hand, what they
earned it for when it is earned once per object, and how close they are to its next tier. Below
are the badges they have started on but not yet earned, closest first. From each earned badge they
feature it on their profile, up to a limit, or hide it from their profile.

**Why this priority**: It is the feature as a person meets it: seeing what they have earned and
what is close is what brings them back.

**Independent Test**: As a person holding two badges and partway to a third, open the Badges page,
find both earned badges and the third in progress with its numbers, feature one and hide the
other, and find the choices stored.

**Acceptance Scenarios**:

1. **Given** a person holding badges, **When** they open the Badges page, **Then** each earned
   badge is listed once, newest first, with its highest tier held, the date that tier was earned,
   and its description.
2. **Given** an earned badge with a further tier, **When** the page is shown, **Then** it shows the
   person's value and the next tier's threshold; **Given** a badge at its top tier, or one earned
   once per object, **Then** it shows no next tier.
3. **Given** a badge awarded by hand, **When** the page is shown, **Then** it names who awarded it.
4. **Given** a badge earned once per object, **When** the page is shown, **Then** it shows how many
   times it was earned and the objects it was earned for, newest first, each linked when the
   object has an address.
5. **Given** badges a person has progress on but holds no tier of, **When** the page is shown,
   **Then** they are listed as in progress with the value and the first tier's threshold, closest
   to earning first; a secret badge, a badge earned once per object and a badge turned off are
   never listed there.
6. **Given** a person with nothing earned and nothing in progress, **When** they open the page,
   **Then** it says so, with a link to the page of every badge when the project mounted one.
7. **Given** a project that mounted the page of every badge and named its route in
   `MVP_COMMUNITY_BADGES["list_url"]`, **When** the Badges page is shown, **Then** it links there;
   **Given** a route name that does not resolve, **Then** it shows no link and does not fail.
8. **Given** fewer featured badges than the limit, **When** the person features a badge, **Then** it
   is featured, and every award they hold of it is; **Given** a featured badge, **When** they stop
   featuring it, **Then** it is no longer featured.
9. **Given** as many featured badges as `MVP_COMMUNITY_BADGES["featured_limit"]` (3 when unset),
   **When** the person features another, **Then** nothing changes and they are told the limit is
   reached.
10. **Given** a featured badge, **When** the person hides it, **Then** it is hidden and no longer
    featured; **Given** a hidden badge, **When** they feature it, **Then** it is featured and no
    longer hidden; **When** they show it again, **Then** it is no longer hidden.
11. **Given** a choice made, **When** the page returns, **Then** it confirms what changed, and the
    page shows the badge's new state.
12. **Given** a request to feature or hide a badge the person does not hold, a badge turned off, or
    one that does not exist, **When** it is sent, **Then** nothing changes for anyone; a request
    by GET changes nothing.
13. **Given** someone not signed in, **When** they open the Badges page or send a choice, **Then**
    they are sent to sign in and nothing changes.
14. **Given** the app installed, **When** a signed-in person opens the Account Center, **Then** its
    menu has a Badges entry in the package's group; **Given** the app's URLs included, **Then**
    the overview also has a card leading to the Badges page, and **Given** them not included,
    **Then** it has no such card.
15. **Given** a badge turned off, **When** the page is shown, **Then** the person's awards of it are
    not listed.

---

### User Story 3 - Anyone browses every badge and how many people earned it (Priority: P2) — **delivered**

Delivered in https://github.com/django-mvp/django-mvp-community/pull/96

Issue: https://github.com/django-mvp/django-mvp-community/issues/99

A developer mounts the page of every badge at an address of their choosing. Anyone who opens it,
signed in or not, sees every enabled badge with its tiers and thresholds and how many people have
earned it, most earned first. A signed-in person also sees which tier they hold of each. A secret
badge shows only that it exists and how many earned it, until the viewer holds it.

**Why this priority**: It shows people what there is to earn, but a person can earn and manage
their badges without it.

**Independent Test**: Mount the view, hold one badge, open the page signed in and signed out, and
find every enabled badge with its count, your tier on the one you hold only when signed in, and a
secret badge you do not hold shown without its name.

**Acceptance Scenarios**:

1. **Given** the project mounts `BadgeListView` at an address and names it, **When** anyone opens
   it, **Then** every enabled badge is listed once with its description, its tiers with their
   thresholds when it has more than one, and how many people hold it, ordered by most people
   first and then by slug.
2. **Given** a badge turned off, **When** the page is shown, **Then** it is not listed.
3. **Given** a signed-in person who holds a badge, **When** the page is shown, **Then** that badge
   shows the highest tier they hold, and the tiers they have reached are told apart from those
   they have not.
4. **Given** a secret badge the viewer does not hold, which is every secret badge for a viewer who
   is not signed in, **When** the page is shown, **Then** that badge shows only that a secret badge
   exists and how many people hold it, and its name, description, icon and tiers appear nowhere in
   the page.
5. **Given** a secret badge the viewer holds, **When** the page is shown, **Then** it is shown in
   full.
6. **Given** someone not signed in, **When** they open the page, **Then** it is shown without
   anyone's tiers.
7. **Given** more badges than fit one page, **When** the page is shown, **Then** it is split into
   pages.
8. **Given** no enabled badges, **When** the page is shown, **Then** it says there are none.
9. **Given** a signed-in person and the app's URLs included, **When** the page is shown, **Then** it
   links to their Badges page.
10. **Given** the view mounted with its options passed to `as_view()`, such as a lead line,
    **When** the page is shown, **Then** it uses them.

---

### User Story 4 - A developer shows a person's featured badges on the project's profile page (Priority: P2) — **delivered**

Delivered in https://github.com/django-mvp/django-mvp-community/pull/96

Issue: https://github.com/django-mvp/django-mvp-community/issues/100

A developer places one component on the project's own profile page, giving it the person whose
profile it is. Visitors see the badges that person features, each with its tier. On their own
profile, a person who has earned badges but features none gets a link to choose some.

**Why this priority**: Featuring a badge only means something once a profile shows it, but the
profile page is the project's own, so this is one component for a developer to place.

**Independent Test**: Place `<c-mvp_community.badges.featured :user="person" />` on a profile page,
feature two badges as that person, and find exactly those two on their profile as seen by someone
else.

**Acceptance Scenarios**:

1. **Given** a person featuring badges, **When** anyone views a page with the component for them,
   **Then** it shows exactly their featured badges that are not hidden and not turned off, each
   with the highest tier they hold, and how many times for a badge earned once per object.
2. **Given** a person featuring none, **When** someone else views their profile, **Then** the
   component draws nothing.
3. **Given** the person viewing their own profile, with badges earned and none featured, **When** it
   is shown, **Then** it links to their Badges page to choose some; **Given** nothing earned,
   **Then** it draws nothing.
4. **Given** the person viewing their own profile with badges featured, **When** it is shown,
   **Then** it links to their Badges page to change them.
5. **Given** a developer who wants one badge, a list of badges, a tier or a person's progress drawn
   elsewhere, **When** they use the app's components for one badge, a list of badges, a tier and
   progress toward a tier, **Then** each draws what it is given and can be replaced by overriding
   its one template.

---

### User Story 5 - Staff create badges and award or take them back by hand in the admin (Priority: P2) — **delivered**

Delivered in https://github.com/django-mvp/django-mvp-community/pull/96

Issue: https://github.com/django-mvp/django-mvp-community/issues/101

A staff member creates a badge in the admin with a name, a description and an icon, and awards it
by hand to a person, recorded as awarded by them. They can award a badge defined in code by hand
too, and take back any award by deleting it. A badge defined in code keeps its definition from the
code: in the admin it can be turned on or off, and nothing about it changed.

**Why this priority**: Some badges, such as "Founding member", are not measured by anything, and
some awards need correcting, but a project can award badges without it.

**Independent Test**: As staff, create a badge, award it to a person, find it on that person's
Badges page as awarded by you, delete the award and find it gone and the count back at zero.

**Acceptance Scenarios**:

1. **Given** a staff member with permission, **When** they create a badge with a name, a
   description, an icon, and whether it is secret and enabled, **Then** it is stored with a slug
   taken from its name, and it appears on the page of every badge.
2. **Given** an enabled badge, created in the admin or defined in code, **When** staff award it to a
   person, **Then** the person holds it, recorded as awarded by that staff member,
   `badge_awarded` is sent, and the badge's count of people goes up.
3. **Given** a person who already holds that tier of the badge, **When** staff award it to them
   again, **Then** the admin refuses and nothing is stored.
4. **Given** the form to award a badge by hand, **When** it lists the badges, **Then** it offers every
   enabled badge, those defined in code included, and none that is turned off; **Given** a badge
   with more than one tier, **Then** staff choose the tier, the first by default.
5. **Given** an award made by hand, **When** a check or the sweep finds the badge's measure no
   longer reaches it, even on a revocable badge, **Then** the award is kept: only staff take it
   back.
6. **Given** a tier of a code badge awarded to a person by hand, **When** the person's measure later
   reaches that tier, **Then** they are not awarded it a second time: the database's unique
   constraint holds, and the award stays recorded as made by hand.
7. **Given** an award, **When** staff delete it, or several at once, **Then** each is taken back,
   `badge_revoked` is sent for each, and the counts are updated.
8. **Given** an award of a badge defined in code that its measure still reaches, **When** staff
   take it back, **Then** it is earned again at the person's next check: turning the badge off is
   the way to stop it being earned.
9. **Given** an existing award, **When** staff open it, **Then** it can be read but not changed.
10. **Given** a badge defined in code, **When** staff open it, **Then** its name, slug, tiers and
    whether it is secret come from the code and cannot be changed, it can be turned on or off, and
    it cannot be deleted while its definition is in the code.
11. **Given** a badge whose definition has been removed from the code, **When** staff open it,
    **Then** they can turn it off or delete it, and deleting it removes its awards.
12. **Given** people's progress, **When** staff open it in the admin, **Then** it can be read and
    filtered by badge, but not added or changed.

---

### User Story 6 - A person is told when they earn a badge (Priority: P2) — **delivered**

Delivered in https://github.com/django-mvp/django-mvp-community/pull/96

Issue: https://github.com/django-mvp/django-mvp-community/issues/102

When the notifications feature is installed, a person who earns a badge gets a "Badge earned"
notification, a type they can turn off on their notification preferences page like any other.
When the activity feature is installed, earning a badge is an activity entry that the person's
followers see. Neither happens for badges the sweep fills in, and a secret badge never adds an
activity entry.

**Why this priority**: Being told is what makes earning a badge noticed, but badges work without
either feature installed.

**Independent Test**: With both features installed, have a person reach a tier through a check,
and find one "Badge earned" notification for them linking to their Badges page and one activity
entry of them earning it; then run the sweep for a backfilled award and find neither.

**Acceptance Scenarios**:

1. **Given** the notifications feature and the badges app installed, **When** a person opens their
   notification preferences, **Then** "Badge earned" is listed as a type they can turn off on each
   channel.
2. **Given** a person who has it on, **When** they earn a tier through a check, a watched model or
   an award by hand, **Then** they get one notification for each tier earned, naming the badge
   and the tier when the badge has more than one, linking to their Badges page.
3. **Given** a person who turned the type off, **When** they earn a badge, **Then** they get no
   notification of it on any channel they turned it off for.
4. **Given** an award found by the sweep, **When** it is stored, **Then** no notification and no
   activity entry is written.
5. **Given** a secret badge, **When** a person earns it, **Then** they are notified, and no activity
   entry is written.
6. **Given** the activity feature and the badges app installed, **When** a person earns a badge
   that is not secret, **Then** one activity entry records them earning it, naming its tier when it
   has more than one, and it appears in feeds as any entry does.
7. **Given** an award taken back, **When** it is removed, **Then** no notification is sent and
   earlier activity entries stay.
8. **Given** the notifications or activity feature not installed, **When** a badge is earned,
   **Then** nothing is sent for that feature, and the badges app imports none of its packages.

---

### Edge Cases

Each case below that concerns code already on `main` was checked against that code.

- **A project that installs the badges app without including its URLs** gets no overview card:
  the overview template on `main` draws an extra's card only when `{% url … as %}` resolves, and
  the badges card follows the same rule. The menu entry follows the installed app, as the
  activity extra's entry does on `main`.
- **The Account Center entry** joins the package's existing "Community" group in the Account
  Center menu, beside Notifications and Following, as the other extras' entries do.
- **"Badge earned" on the preferences page**: the notifications extra's preferences page on `main`
  lists every registered notification type, so the type appears there with no change to that page.
- **An activity entry about a badge** names the badge in plain text: the activity entry component
  on `main` links an object only when it has an address, and a badge has none of its own.
- **Icons**: the extras on `main` ship no icon definitions. The activity documentation has the
  project register the icon names its components draw, and an icon name that is not registered
  raises an error rather than drawing nothing. Badges follow the same rule: the documentation names
  every icon the app draws, and a badge's own icon is a name the project registers.
- **A custom user model**: awards, progress and the admin use `AUTH_USER_MODEL`, and the test
  project on `main` already runs with a user model keyed by UUID.
- **Importing without extras**: the test on `main` imports every module outside
  `mvp_community.integrations` with each extra's packages blocked. The badges app is outside
  `integrations`, so it imports no extra's packages; its connections to notifications and
  activity live in those extras' integration modules.
- **A measure that returns a negative number** is treated as 0.
- **A badge removed from the code** keeps its awards, is no longer checked, and shows under the
  name stored for it.
- **A person who is deleted** loses their awards and progress, and each badge's count of people is
  right after the next sweep.
- **A badge's slug** never changes once people hold it: renaming the badge in code keeps its
  awards.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: The badges app MUST be the Django app `mvp_community.contrib.badges`, added to
  `INSTALLED_APPS` on its own, with its own migrations, installed with a `badges` extra that adds
  no packages. Without it in `INSTALLED_APPS`, a project MUST get no badge tables, pages, menu
  entries or notification type.
- **FR-002**: A developer MUST be able to define a badge in code as a class in any installed app's
  `badges.py`, registered by a decorator, with a slug, a name, a description, an icon, its tiers
  and a `measure(user)`. The app MUST find every app's `badges.py` at start-up.
- **FR-003**: Each tier MUST have a threshold and MAY have a name and a colour; a tier without a
  name MUST be given one from its position. Wherever a tier is shown, its name MUST be shown with
  it, so a tier is never told apart by colour alone.
- **FR-004**: A badge MAY be set as earned once per object, secret, revocable and watching models;
  revocable MUST be off unless the badge turns it on.
- **FR-005**: Every badge defined in code MUST have a stored row under its slug once migrations
  run, kept in step with the code's name, description and secret setting, so a badge later
  removed from the code is still shown by its name. Two badges with the same slug, or a badge
  without one, MUST stop the project starting with an error naming it.
- **FR-006**: `badges.check(user)`, optionally limited to some badges, MUST measure the person
  against every enabled badge defined in code, store their progress per badge, award every tier
  reached and not held, take back awards of revocable badges that no longer apply, other than
  awards made by hand, and return what changed. It MUST do nothing for a person who is not saved.
- **FR-007**: A badge earned once per object MUST award one award per object it returns, store as
  progress the number of objects, and, when revocable, take back the awards for objects it no
  longer returns, other than awards made by hand.
- **FR-008**: A badge watching a model MUST be checked again for the person each saved or deleted
  object is about, found through the path the badge names, once the change is committed, and not
  when it is rolled back.
- **FR-009**: The database MUST make it impossible for one person to hold the same tier of a badge
  twice, or the same badge for the same object twice, so checks running at once give one award.
- **FR-010**: `manage.py badges_sweep` MUST check every person against every enabled badge defined
  in code, marking the awards it adds as found by the sweep, take back what no longer applies on
  revocable badges other than awards made by hand, recount every badge's number of people, and report how many awards it added and
  took back. Running it twice in a row MUST change nothing the second time.
- **FR-011**: Each badge MUST keep a count of the people who hold it, updated by every award and
  every award taken back, and repaired by the sweep.
- **FR-012**: The app MUST send `badge_awarded` for every new award once it is committed, with the
  award and whether the sweep found it, and `badge_revoked` for every award taken back, with the
  award.
- **FR-013**: `badges.award(user, badge, by=..., obj=..., tier=...)` MUST award a badge by hand,
  recording who awarded it, and MUST change nothing when the person holds that tier, or that
  badge for that object, already. An award made by hand MUST be taken back only on purpose,
  through `badges.revoke(awards)` or the admin, never by a check or the sweep.
  `badges.revoke(awards)` MUST take the awards it is given back, sending `badge_revoked`.
- **FR-014**: A badge turned off MUST NOT be checked, awarded or taken back, and its awards MUST be
  kept and shown nowhere until it is turned on again.
- **FR-015**: A new tier of a badge MUST take the featured and hidden choices the person made for
  the tiers of it they already hold.
- **FR-016**: The app MUST add a Badges page to the Account Center, for signed-in people only, with
  an entry in the package's Account Center menu group, and a card on the Account Center overview
  shown only when the app's URLs are included.
- **FR-017**: The Badges page MUST list each badge the person holds once, newest first, with its
  highest tier, when it was earned, who awarded it when awarded by hand, how many times and for
  which objects when earned once per object, and their value and the next tier's threshold when
  there is a next tier.
- **FR-018**: The Badges page MUST list as in progress the enabled badges the person has progress
  on and holds no tier of, closest to earning first, leaving out secret badges and badges earned
  once per object.
- **FR-019**: With nothing earned and nothing in progress, the Badges page MUST say so.
- **FR-020**: A person MUST be able to feature a badge they hold, up to
  `MVP_COMMUNITY_BADGES["featured_limit"]`, stop featuring it, hide it from their profile and show
  it again, by POST only. Hiding MUST stop featuring; featuring MUST stop hiding. A choice MUST
  apply to every award of that badge they hold. A request past the limit, or about a badge they do
  not hold, a badge turned off or one that does not exist, MUST change nothing, and the person
  MUST be told what happened.
- **FR-021**: The app MUST read one setting, `MVP_COMMUNITY_BADGES`, a dict with `featured_limit`
  (default 3) and `list_url` (default `"badges"`), the name of the route of the page of every
  badge. Pages MUST link there only when the name resolves.
- **FR-022**: The app MUST provide `BadgeListView`, a view a project mounts at an address it
  chooses, taking its options as `as_view()` arguments, that lists every enabled badge once, most
  people first and then by slug, split into pages, with its tiers and thresholds, how many people
  hold it, and, for a signed-in viewer, the highest tier they hold. It MUST work for people who are
  not signed in.
- **FR-023**: A secret badge MUST show its name, description, icon and tiers only to people who hold
  it. Elsewhere it MUST appear only as a secret badge with its count of people, MUST NOT appear in
  anyone's progress, and earning it MUST NOT write an activity entry.
- **FR-024**: The app MUST ship the component `mvp_community.badges.featured`, which, given a person,
  shows their featured badges that are not hidden and not turned off; draws nothing when there are
  none; and, on the person's own profile, links to their Badges page, to choose some when they have
  earned badges and feature none, or to change them.
- **FR-025**: The app MUST ship components for a badge's picture, a tier, one badge, a list of
  badges and progress toward a tier, which the pages and the profile component are built from and a
  developer can place anywhere.
- **FR-026**: The admin MUST let staff with permission create badges with a name, a slug filled from
  it, a description, an icon, and whether each is secret and enabled; award any enabled badge, one
  defined in code included, to a person by hand, choosing the tier when it has more than one,
  recorded as awarded by them and refused when they hold that tier; and take back any award, singly
  or several at once, sending `badge_revoked` for each.
- **FR-027**: In the admin, a badge defined in code MUST show its name, slug, tiers and secret
  setting from the code, read-only, MUST be able to be turned on or off, and MUST NOT be deletable
  while it is defined in code. Awards MUST be read-only once given, and progress MUST be
  read-only.
- **FR-028**: With the notifications feature installed, the app MUST register a "Badge earned"
  notification type, which a person can turn off on each channel, and send it to a person for each
  award they earn other than those the sweep finds, naming the badge, and its tier when it has more
  than one, and linking to their Badges page. The code that imports the notifications packages MUST
  live in `mvp_community.integrations.notifications`.
- **FR-029**: With the activity feature installed, the app MUST write one activity entry for each
  award a person earns, other than those the sweep finds and those of secret badges, recording them
  as having earned the badge and its tier when it has more than one. The code that imports the
  activity packages MUST live in `mvp_community.integrations.activity`.
- **FR-030**: Taking an award back MUST NOT send a notification or remove activity entries.
- **FR-031**: The Badges page and the page of every badge MUST run a number of queries that does
  not grow with the number of badges, awards or objects shown.
- **FR-032**: Every template and component the app ships MUST be replaceable by overriding that one
  template, and every string it shows MUST be translatable.
- **FR-033**: The documentation MUST cover installing the app and the extra, including its URLs,
  defining a badge with every option, calling `check`, watching models, scheduling `badges_sweep`,
  the signals, `award` and `revoke`, the setting, mounting `BadgeListView`, every component and its
  attributes, the icon names to register, what the admin offers, and what the notifications and
  activity features add. The README's list of extras and its public surface MUST name the app, and
  the CHANGELOG MUST record it.
- **FR-034**: This feature's pull request MUST make each rewrite listed under "Rules this changes".

### Traceability

| Story | Requirements |
|---|---|
| US1 | FR-001, FR-002, FR-003, FR-004, FR-005, FR-006, FR-007, FR-008, FR-009, FR-010, FR-011, FR-012, FR-013, FR-014, FR-015, FR-032, FR-033, FR-034 |
| US2 | FR-014, FR-016, FR-017, FR-018, FR-019, FR-020, FR-021, FR-023, FR-031, FR-032, FR-033 |
| US3 | FR-021, FR-022, FR-023, FR-031, FR-032, FR-033 |
| US4 | FR-024, FR-025, FR-032, FR-033 |
| US5 | FR-011, FR-012, FR-026, FR-027, FR-032, FR-033 |
| US6 | FR-023, FR-028, FR-029, FR-030, FR-032, FR-033 |

### Key Entities

- **Badge**: something a person can earn, defined in code or created by staff in the admin, with a
  slug that never changes, whether it is enabled and secret, and a count of the people who hold
  it. A badge defined in code takes its name, description, icon and tiers from the code. A badge
  created in the admin has one tier and is awarded by hand. Staff can award any enabled badge by
  hand.
- **Award**: one person earning one tier of a badge, or a badge once for one object, with when it
  was earned, who awarded it when awarded by hand, and whether the person features or hides it.
- **Tier**: one level of a badge, reached at a threshold, with a name.
- **Progress**: how far one person is toward a badge's next tier: the value the badge last
  measured for them.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: A developer adds a badge with tiers to a project by installing the app, including its
  URLs and writing one class in an app's `badges.py`; a person who passes a threshold holds that
  tier after the next check, watched save or sweep, with no other code written.
- **SC-002**: However many checks run at the same time, no person ever holds the same tier of a
  badge, or the same badge for the same object, twice.
- **SC-003**: After `badges_sweep`, running it again awards nothing, takes back nothing and changes
  no count.
- **SC-004**: A person features or hides a badge from their Badges page in one action, and the
  profile component then shows exactly the badges they feature.
- **SC-005**: A secret badge's name and description appear on no page or component and in no
  activity entry seen by someone who does not hold it.
- **SC-006**: A project that does not add the app to `INSTALLED_APPS` gets no tables, pages, menu
  entries or notification type from it.
- **SC-007**: The Badges page and the page of every badge run the same number of queries for 3
  badges as for 30.

## Rules this changes

Each of these lines is contradicted by this feature and is rewritten in its pull request (FR-034).

1. **`README.md`, the one-sentence summary at the top**, also the `description` in
   `pyproject.toml`: "Notifications, mail and activity pages for django-mvp projects, built on
   established Django packages". Badges are not built on an established package. Rewritten to:
   "Notifications, mail, activity and badges pages for django-mvp projects, built on established
   Django packages where one exists".
2. **`README.md`, *Scope & philosophy*, first paragraph**: "django-mvp-community gives a django-mvp
   project the pages and components for keeping people in touch with the site and with each
   other: notifications and their preferences, push and reminders, email, and activity feeds. Each
   is built on an established Django package, and this package supplies what those packages leave
   to you". Rewritten to add badges to the list, and to say that each is built on an established
   Django package where a maintained one exists, and that badges, which no maintained package
   provides, are an app of the package's own with its own models.
3. **`README.md`, *Extras***: "The extras are `notifications`, `push`, `mail`, `activity` and
   `sharecards`." and "A project switches an extra on by installing it and importing from that
   module." Rewritten to add `badges`, and to say that the badges extra is switched on by adding
   `mvp_community.contrib.badges` to `INSTALLED_APPS`.
4. **`CONSTITUTION.md`, Article XII — Scope**: "It does not decide who is notified, when, or how:
   the packages each extra is built on do." The badges app notifies a person when they earn a
   badge. Rewritten to: "It does not decide who is notified, when, or how, except that the badges
   app tells a person about a badge they earned: the packages each extra is built on do." The
   footer's version and date are updated as its rules require.
5. **`CONTEXT.md`, *Terms deliberately not used*, Engine**: "implies this package decides who is
   notified, when, or how. It does not." Rewritten to name the one exception, the "Badge earned"
   notification.
6. **`CONTEXT.md`, Extra**: "named at install time: `notifications`, `push`, `mail`, `activity` or
   `sharecards`". Rewritten to add `badges`.
7. **`CONTEXT.md`, Integration module**: "Each extra with code of its own has one, named
   `mvp_community.integrations.<extra>`". The badges extra has code of its own and no integration
   module, because it brings no packages. Rewritten to say that each extra whose code imports its
   packages has one, and that the badges extra's code is its own app, `mvp_community.contrib.badges`.

Read and left unchanged: GOALS.md (G10 is already there), Articles I to XI, XIII and XIV of the
constitution, the README's *Scope & philosophy* list of what the package is not (it already allows
models for a feature no maintained package provides), and ADRs 0001 to 0005. ADR 0001 is followed
as written: the page of every badge is a view the project mounts, and the Badges page is built
into the Account Center with its route and menu entry.

## Assumptions

- No maintained Django package awards badges, so the app owns its models, as Articles XII and XIII
  of the constitution allow.
- Checks run in the request or command that triggers them; there is no task queue.
- A person's profile page is the project's own; the app ships the component for it, not the page.
- The demo project defines badges over its own posts and comments, mounts the page of every badge,
  and places the featured badges on its person page, so every screen can be tried in it.
- Out of scope: points, levels, leaderboards, streaks, Open Badges export, badges for teams,
  nominations and claim codes.
