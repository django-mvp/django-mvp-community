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
