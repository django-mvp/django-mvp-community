# Planning notes: Badges people earn, with tiers and progress

The maintainer's words and the plan he approved, for the build to answer one by one. Each
paragraph is one note.

"G10 does not need to be expected. The names "badges" is fines. Go ahead with everything."

"The prototype is perfectly fine for now."

The approved plan: the app is `mvp_community.contrib.badges`, its own Django app with its own
migrations, installed with a `badges` extra that adds no packages. The person is
`AUTH_USER_MODEL`. Revocable is off by default. Database unique constraints make duplicate awards
impossible. No Celery. One setting, `MVP_COMMUNITY_BADGES`, with `featured_limit` (default 3) and
`list_url`.

Out of scope, as approved: points, levels, leaderboards, streaks, Open Badges export, team badges,
nominations and claim codes.

The prototype: branch `prototype-badges`, recorded in
https://github.com/django-mvp/django-mvp-community/issues/91, with its hand-over in
[`PROTOTYPE.md`](https://github.com/django-mvp/django-mvp-community/blob/prototype-badges/PROTOTYPE.md).
This feature is the whole of it: the six features `PROTOTYPE.md` proposes are this one feature's
six stories. The build starts from the files under "The look" in `PROTOTYPE.md`: the two page
templates, the ten components under `cotton/mvp_community/badges/`, the overview card line, the
admin, and the views that draw them. Its "Duplication to remove" and "Faked or skipped" lists are
work for the build: syncing code badges once after migrate rather than on every check, batching
the sweep, keeping the count without recounting on every award, and revoking per-object awards
without loading them all.

Seen in the prototype and outside this feature: on a phone, the demo's signed-out header lets a
long site name run under its buttons
(https://github.com/django-mvp/django-mvp-community/issues/94), and the demo's person page lets a
long name overlap the follower count
(https://github.com/django-mvp/django-mvp-community/issues/95).
