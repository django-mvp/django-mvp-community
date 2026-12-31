# Prototype: badges people earn

Issue: https://github.com/django-mvp/django-mvp-community/issues/91. Branch `prototype-badges`,
never merged. Seed with `uv run python manage.py seed_badges_prototype`.

## Component plan

Every piece of every screen, and what draws it. Searches run with `manage.py cotton_components`.

| Screen | Piece | Built from |
|---|---|---|
| everywhere | A badge's picture: its icon in a hexagon, coloured for the tier; grey when not earned; a lock when secret | new `mvp_community.badges.medal`: `c-mask shape="hexagon"` + `c-icon`. Searched "icon in a coloured shape", "award medal achievement", "badge", "shape": `c-mask` and `c-avatar` are the only shapes, and `c-avatar` draws initials or a photo, never an icon |
| everywhere | A tier as text and colour | new `mvp_community.badges.tier`: `c-badge` with the tier's variant and its name |
| everywhere | One badge, inline | new `mvp_community.badges.badge`: `medal` + name + `tier`. Plan's "component for one badge" |
| profile, lists | A list of badges | new `mvp_community.badges.list`: a wrapping row of `badges.badge`. Searched "row of small labels": nothing |
| account, catalogue | Progress to the next tier | new `mvp_community.badges.progress`: `c-progress` with a label and "7 of 10" as text. Searched "progress toward a goal": `c-progress`, `c-radial-progress`, `c-steps`; the bar alone has no visible numbers |
| Account Center overview | The card leading to the Badges page | new `mvp_community.badges.account_card`, the same shape as `activity.following_card` (`c-card` with `href`) |
| Badges page (Account Center) | Earned badges, one row each, with Feature and Hide | `c-card` > `c-list` > new `mvp_community.badges.award_row`: `c-mvp.list.row` with `c-mvp.list.row.action` (menu with a mouse, sheet on touch, as house style says) |
| Badges page | Badges in progress, one row each | `c-card` > `c-list` > new `mvp_community.badges.progress_row`: `c-list.row` with `medal` and `progress` |
| Badges page | Nothing earned yet | `c-mvp.page.list.empty` |
| Badges page | Section headings | `c-mvp.section` |
| Badges page | Result of Feature or Hide | django messages, drawn by the shell |
| Every badge page | One card per badge: medal, name, description, tiers, how many earned it, your tier | `c-mvp.grid` > new `mvp_community.badges.card`: `c-card` + `c-card.body` + `medal` + `tier` + `c-mvp.text` |
| Every badge page | Empty | `c-mvp.page.list.empty` |
| Profile page (project's own) | Featured badges | new `mvp_community.badges.featured`: `c-card` + `c-card.header` + `badges.list`; the person's own profile with nothing featured gets a link to the Badges page |
| Admin | Create badges, award by hand, change enabled | Django admin |

## Hand-over

_Written once the prototype is shown and liked; see the sections below as they fill in._
