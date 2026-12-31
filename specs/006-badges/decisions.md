# Decisions: Badges people earn, with tiers and progress

Every place the issue and the prototype left a choice open, what was chosen, and why. Each can be
changed before the build starts.

## The reading of the feature

- **What it is and for whom.** Developers gain a way to define badges people earn, in code, and
  site users gain a Badges page in the Account Center, a page of every badge, featured badges on a
  profile, and a notification when they earn one. Staff gain badges they create and award by hand.
- **Boundary.** The whole of the `prototype-badges` branch is this one feature. The documentation
  of the app is part of it (constitution Article VI). The two demo layout faults the prototype
  found, a long site name in the signed-out header and a long name on the person page, are outside
  it. The rule changes that allow the app to own models were made before this feature, in the
  change that added G10 and R10.
- **Goal.** G10, which the change before this one added as Aspirational.
- **Stories.** Six, one per thing a person sets out to do, with a developer's and a site user's
  stories kept apart: defining badges (developer), seeing and choosing one's own (person), browsing
  every badge (anyone), showing featured badges on a profile (developer), awarding by hand (staff),
  and being told (person).

## Self-resolved

1. **Every tier passed is awarded, and each award is announced.** A person whose measure jumps past
   several thresholds gets each tier as its own award, and a notification for each. This is what
   the prototype does, and it keeps one rule: an award is one tier. A project that finds this
   noisy can listen to `badge_awarded` itself.
2. **Staff can award any enabled badge by hand, one defined in code included, and an award made by
   hand is taken back only by staff.** The agreed prototype's hand-over has staff award "any
   badge" to a person. For a badge with more than one tier, staff choose the tier, the first by
   default, as `badges.award` already takes one. A check or the sweep never takes back an award
   made by hand, even on a revocable badge whose measure no longer reaches it, because the measure
   did not give it. A tier awarded by hand that the person later reaches by measure is not awarded
   twice: the unique constraint on a person's tier of a badge holds, and the award stays recorded as
   made by hand. A badge defined in code still takes its definition from the code: in the admin it
   can only be turned on or off.
3. **Taking back an award of a code badge that still applies is undone at the next check.** The
   measure decides a code badge, so the award comes back; turning the badge off is the documented
   way to stop it. Making admin removals stick would need a record of refusals, which nothing asked
   for.
4. **A badge removed from the code can be deleted in the admin.** The prototype refuses to delete
   any code badge because the next sync would recreate it. Once its definition is gone nothing
   recreates it, so refusing would leave staff unable to clear it. Its row keeps the name and
   description the code last gave it, so it is still shown by name until it is turned off or
   deleted.
5. **Icons are registered by the project, as the other extras do.** The prototype's hand-over says
   the package should ship default icons "the way the other optional features do", but no extra on
   `main` ships icon definitions: the activity documentation has the project register its icon
   names, and an unregistered name raises an error. Badges follow `main`, and the documentation
   lists the names.
6. **A secret badge is notified to its earner.** The notification reaches only them, so it reveals
   nothing; the activity entry, which followers see, is never written for it.
7. **Taking an award back sends nothing to the person and leaves activity entries.** Activity
   records what happened, and a notification that a badge was taken away was not asked for.
8. **The menu entry follows the installed app, and the overview card follows the URLs.** This is
   how the activity extra behaves on `main`.
9. **A deleted person's awards go with them, and the badges' counts are right again after the next
   sweep.** Recounting on every account deletion would add work to a path the app does not own; the
   sweep already repairs counts.
10. **The rule changes this feature needs are made in this feature's pull request.** Four places still say
    the package decides nothing about who is notified, or list the extras without `badges`: the
    README's summary, *Scope & philosophy* and *Extras*, constitution Article XII, and three
    entries in CONTEXT.md. Each is quoted, with its rewrite, under "Rules this changes" in
    `spec.md`.

## Taken while planning the build

## D1 — A hand award is a field of its own

**Decision**: `Award.by_hand` is a boolean, set when an award is made through `badges.award` or the
admin. A check and the sweep never take back an award with it set, and `awarded_by` stays the record
of who made it.

**Why**: the specification says an award made by hand is taken back only by staff. Reading "by hand"
off `awarded_by` would let deleting a staff member's account (which clears that field) turn their
awards into ones a revocable badge takes back.

**Revisit if**: awards can be made by something other than a person.

**ADR:** none — a detail of this feature's award model, kept in `plan.md` and the model's help text.

## D2 — A choice that cannot apply answers the same way every time

**Decision**: a request to feature or hide a badge that does not exist, is turned off or is not held
by the person redirects to the Badges page with one warning message and changes nothing.

**Why**: answering "not found" for some and "not held" for others would let anyone test whether a
secret badge's slug exists.

**Revisit if**: secret badges are removed.

**ADR:** none — covered by the specification's scenario 12 of the second story and its security
requirement on secret badges.

## D3 — The admin awards through the same path as `badges.award`

**Decision**: the admin's add form asks for a person and one choice of badge and tier, and saving it
goes through `Award.objects.grant`, so the count, the signal and `by_hand` are one implementation.

**Why**: the prototype wrote the award in the admin and then announced it separately, and offered a
badge but no tier, so a second tier could not be awarded by hand.

**Revisit if**: a badge can have more tiers than a select can reasonably list.

**ADR:** none — implementation detail of the admin.

## D4 — `badges.award` requires who awarded it

**Decision**: `badges.award(user, badge, by, obj=None, tier=1)` takes `by` as a required argument.

**Why**: an award without a recorded maker would be indistinguishable from an earned one, and the
specification says a hand award records who made it.

**Revisit if**: a project needs to award on behalf of a system rather than a person.

**ADR:** none — a signature choice documented on the function.

## D5 — The shared components are built in the first story

**Decision**: the five components for a badge's picture, a tier, one badge, a list and progress are
built with the first story, ahead of the pages that use them.

**Why**: the prototype's hand-over assigns them to the first feature, and the second to fourth
stories draw them. The specification lists their requirement under the fourth story; their
acceptance scenario is tested there.

**Revisit if**: a second consumer of the components appears outside this package.

**ADR:** none — build order only.

## Decided while planning

## D6 — A secret badge a person features shows on a profile only to people who may see it

**Decision**: the featured badges component leaves out a secret badge unless the viewer is the person
or holds that badge themselves. The shared one-badge component draws what it is given and knows
nothing of viewers; the lock is drawn only on the page of every badge.

**Why**: a person may feature any badge they hold, a secret one included, and the specification says
a secret badge's name, description, icon and tiers appear only to people who hold it (FR-023, SC-005).
The profile component is the one place that could show it to someone else. The reading closest to the
approved text is to leave it out for them, rather than to draw a locked badge on someone's profile.

**Revisit if**: people should be able to show off a secret badge once earned.

**ADR:** none — follows the specification's secret-badge rule.

## D7 — A badge added to the code gets its row at the next migrate or sweep

**Decision**: rows are made after `migrate` and by `badges_sweep`; a check skips a badge with no row
yet. The post-migrate receiver does nothing when the badge table is not in the migration state.

**Why**: creating rows lazily on every check was extra work for a case a deployment already covers by
running `migrate`; the receiver guard keeps `migrate mvp_community_badges zero` working.

**Revisit if**: projects add badges without running migrations.

**ADR:** none — implementation detail.

## D8 — A hand award of a once-per-object badge has no object

**Decision**: the admin offers no object, so a hand award of a once-per-object badge stores none, counts
once on the person's Badges page, and lists no object.

**Why**: the specification lets staff award any enabled badge by hand and the admin form has no way to
name an object.

**Revisit if**: staff need to award a badge for a particular object.

**ADR:** none — a limit of the admin form.

## D9 — A UUID-keyed user model is tested in a fresh interpreter

**Decision**: the test that a person keyed by a UUID is awarded like any other starts a fresh
interpreter whose settings name the UUID user model from the start, rather than using the
`uuid_person` fixture.

**Why**: the fixture switches `AUTH_USER_MODEL` after the models are imported, and `Award.user`
already points at the model that was the user model then, so granting to the fixture's person raises
"Must be User instance". A project with a UUID user model names it before its first migration, which
is what the fresh interpreter does.

**Revisit if**: the suite gains a way to import the models again under another user model.

**ADR:** none — a test choice.

## D10 — A person with no progress row is at 0

**Decision**: a check stores a progress row only when the measured number differs from the stored
one, and a person with no row counts as 0. A person who has never measured above 0 has no row.

**Why**: a row of 0 for every person and every badge adds writes and rows and says nothing a missing
row does not. A page reads a missing row as 0.

**Revisit if**: a page needs to tell "never measured" from "measured 0".

**ADR:** none — a storage detail.

## D11 — Taking awards back returns how many it took

**Decision**: `AwardQuerySet.revoke()` returns the number of awards it deleted, and a check adds it to
`CheckResult.revoked`.

**Why**: the check selects the awards to take back with a query of its own and passes it to
`revoke()`, so only those awards are loaded. Counting them first would cost one more query.

**Revisit if**: `revoke()` is given a way to take back awards without loading them.

**ADR:** none — a return value.

## D12 — Watching reads the registry on each save, and checks only people who still exist

**Decision**: the save and delete receivers ask the registry which definitions watch the model each time
they run, rather than keeping a table built at start-up. The check that runs after the commit skips a
person deleted since (one query), and a save loaded from a fixture checks nobody.

**Why**: a registry swapped in by a test then watches what it defines with no reconnecting, and a
model no badge watches costs one pass over the definitions and nothing else. A person deleted together
with their comments would otherwise be measured and given a progress row after they were gone.

**Revisit if**: a project defines enough badges for the pass over them on every save to show in a profile.

**ADR:** none — an implementation detail.

## D13 — The demo's popular-post badge is both once-per-object and revocable

**Decision**: the demo's "Popular post" badge is earned once for each post with at least 3 comments and
is taken back when a post drops below that. The demo's sweep and watching tests do not use it: the
package's own tests define the badges they need.

**Why**: one badge shows both a per-object award and a revoked one, which the pages must draw.

**Revisit if**: a page needs a revocable tiered badge to look at as well.

**ADR:** none — demo content.

## D14 — Each badge test starts with no stored badges

**Decision**: the `badge_registry` test fixture deletes the stored badge rows as well as swapping in an
empty registry. The deletion goes with the test's own transaction.

**Why**: the demo defines badges, so the test database is migrated with a row for each. A test that
defines its own badges would otherwise see them, and one that counts rows would count the demo's.

**Revisit if**: a test needs the demo's rows.

**ADR:** none — test setup.

## D15 — The demo gains three badges to work towards, and regular.user writes a hundred posts

**Decision**: `demo/badges.py` defines "Well connected" (follow 5), "Well discussed" (25 comments on
your posts) and "Thread starter" (comments from 10 different people). `seed_badges` leaves
regular.user part of the way to each, with no tier earned, and gives them a hundred posts so the
Writer badge is held at Bronze, Silver and Gold.

**Why**: the Badges page lists badges that are started and not earned, and the demo's four other
badges were all earned or secret, so that section had nothing to draw. Gold of Writer needs a hundred
posts.

**Revisit if**: the demo's badges move or the Writer tiers change.

**ADR:** none — demo content.

## D16 — The seed's people

**Decision**: after `seed_badges` on a fresh database, regular.user@example.com is person 1 and
regular.user2@example.com is person 40, and both `/people/1/` and `/people/40/` answer. The seed
makes the second person after `seed_activity` has made the others, so it comes last, and finds the
accounts by address rather than by number.

**Why**: the look check opens the person pages by number, and `seed_activity` fixes everyone before
them.

**Revisit if**: `seed_demo` or `seed_activity` add accounts.

**ADR:** none — demo content.

## D17 — A person saved as the request user is checked after a watched model changes

**Decision**: `check_people` reads the user model from `get_user_model()` instead of the type of the
first person it was given.

**Why**: a view that saves `Post(author=request.user)` hands the check a lazy wrapper around the
person, whose type has no manager, so the check raised after the commit. The Posts page found it.

**Revisit if**: a project's badges watch a model whose path does not end at the user model.

**ADR:** none — a defect fix.

## D18 — The person gathered carries the viewer, so a template can ask for what the viewer may see

**Decision**: `PersonBadges` takes an optional `viewer` and offers `featured_to_viewer` and
`viewer_is_the_person`, which call `featured(viewer)` and `is_the_person(viewer)` with it. The
`person_badges` tag builds it with `request.user` (a signed-out visitor when there is no request).
`featured(viewer)` and `is_the_person(viewer)` are unchanged.

**Why**: a template cannot call a method with an argument, so the featured component could not apply
the secret-badge rule of D6 to a bare `PersonBadges`. Carrying the viewer keeps the rule in one place
and leaves the component free of viewer logic.

**Revisit if**: a second reading needs the viewer, which would suggest the tag return a view of the
person rather than the person.

**ADR:** none — a small addition to a class this feature introduced.

## D19 — Progress refuses deletion on its own pages only, so a badge or person with progress can still be deleted

**Decision**: `ProgressAdmin.has_delete_permission` is false for the progress admin's own views and
true when Django asks it while deleting another model's rows (a badge or a person). Add and change
are false everywhere.

**Why**: Django asks every registered model a deletion cascades to whether it may be deleted. A
plain `False` would make the admin refuse to delete any person, or any badge whose code was
removed, that has a progress row.

**Revisit if**: Django gives the cascade check a way to tell it apart from a direct delete.

**ADR:** none — a detail of the admin this feature introduces.

## D20 — A hand award that loses a race sends staff back to the add form with an error message

**Decision**: when `grant` returns `None` after the form validated, `save_model` stores nothing,
the addition is not logged, and `response_add` redirects to the add form with an error message.
The held-tier check in the form's `clean` still gives the field error with the code `already_held`
in every case but a race.

**Why**: the admin does not let `save_model` return to the form, so a field error at that point
would mean re-implementing the change view.

**Revisit if**: a project reports meeting the race, which would justify rendering the form again.

**ADR:** none — a small detail of the admin this feature introduces.

## D21 — A badge is registered with django-activity-stream and made not followable

**Decision**: `Badge` stays registered so an "earned" entry can name it, and
`mvp_community.integrations.activity.followable.NotFollowable` holds the models whose objects
nobody may follow. The four follow routes the activity extra mounts are the package's own routes
with an address that matches nothing for such a model, and `FollowControlView` answers "not found"
for one. The badges extra adds `Badge` to the set.

**Why**: registering a model lets anyone signed in follow an object of it by its number, which
showed the name of a secret or turned-off badge on their Following page and in a "started
following" entry. The address, not a wrapper around the view, is what changes, so the routes still
resolve to django-activity-stream's own view and the existing route tests hold.

**Revisit if**: django-activity-stream lets a registration say a model is not followable.

**ADR:** none — a detail of the activity integration this feature adds to.

## D22 — User Story 1 scenario 14 reads "any enabled badge"

**Decision**: scenario 14 of User Story 1 says "Given any enabled badge", as FR-014 does.

**Why**: a badge staff turned off cannot be awarded by hand or by a check, so the scenario's "any
badge" overstated it. The wording changes nothing a person can do.

**Revisit if**: a project needs to award a badge that is turned off.

**ADR:** none — a wording correction.
