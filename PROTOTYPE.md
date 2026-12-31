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

The prototype is served at http://devserver:8150/. Seed it with `uv run python manage.py seed_badges_prototype`. Accounts, all with the demo's password: `regular.user@example.com` (every state), `regular.user2@example.com` (nothing earned), `staff.user@example.com` (awards by hand in the admin).

### The features

The split below is a proposal from the prototype; the lane rules decide it. Build order is top to bottom: everything after the first depends on it.

1. **A developer defines badges in code, and people earn them.**
   - Stories: a developer writes a `BadgeDefinition` in an app's `badges.py` (slug, name, description, icon, tiers, `measure(user)`) and registers it; one-off (a single tier at 1), progress and milestone badges are the same class. A badge earned once per object sets `per_object` and writes `objects(user)`. A badge can be `secret`, `revocable`, and list `watches` (model → path to the person), re-checked on save and delete after commit. The project calls `badges.check(user)` or `badges.award(...)`. `manage.py badges_sweep` backfills, revokes what no longer applies (revocable badges only) and repairs counts. Signals `badge_awarded` and `badge_revoked`. Staff turn a badge off with `enabled`.
   - Models: `Badge`, `Award`, `Progress` (this feature owns all three).
   - Screens: none of its own; it is what every screen below reads.
   - Packaging: app `mvp_community.contrib.badges` (label `mvp_community_badges`), extra `[badges]` with no packages, settings `MVP_COMMUNITY_BADGES = {"featured_limit": 3, "list_url": "badges"}`.
2. **A person sees their badges and chooses which show on their profile** (Account Center → Badges).
   - Stories: see what you've earned, each with its tier, when, by whom when awarded by hand, and what for when earned per object; see badges in progress with how close you are to the next tier; feature up to three on your profile; hide one from your profile; the first visit with nothing earned.
   - Screens: http://devserver:8150/account/badges/ (as `regular.user`, and `regular.user2` for empty), the overview card at http://devserver:8150/account/.
   - Depends on 1.
3. **Anyone sees every badge and how many people earned it**, on a page the project mounts where it likes.
   - Stories: browse every enabled badge with its tiers and how many earned it; see which you hold and at what tier; a secret badge shows only that it exists and how many earned it until you hold it; signed out it works without your column.
   - Screens: http://devserver:8150/badges/ (as `regular.user`, as `regular.user2`, and signed out).
   - Depends on 1; the Badges page links to it through `list_url`.
4. **A project shows a person's featured badges on its own profile page.**
   - Stories: a visitor sees someone's featured badges; on your own profile with nothing featured, a link to choose some; nothing at all for someone with nothing featured.
   - Screens: http://devserver:8150/people/1/ (as `regular.user`, own profile; as `regular.user2`, someone else's), http://devserver:8150/people/40/ (empty).
   - Depends on 1 and 2 (featuring is chosen on the Badges page).
5. **Staff create badges and award them by hand in the admin.**
   - Stories: create a badge with a name, description and icon; award it (and any badge) to a person, recorded as awarded by you; take an award back; see progress read-only; a badge defined in code can't be deleted or renamed in the admin.
   - Screens: http://devserver:8150/admin/mvp_community_badges/award/add/, http://devserver:8150/admin/mvp_community_badges/badge/ (as `staff.user`).
   - Depends on 1.
6. **A person is told when they earn a badge.**
   - Stories: a "Badge earned" notification, which people can turn off in their notification settings, when the notifications feature is installed; an entry in the activity stream when the activity feature is installed. Neither fires for awards the sweep backfills, and the activity entry is never written for a secret badge, so earning one doesn't reveal it to followers.
   - Code: `mvp_community/integrations/notifications/badges.py`, `mvp_community/integrations/activity/badges.py`, wired in `BadgesConfig.ready`.
   - Depends on 1.

Resolve work, no new way for anyone: the documentation of the app (a how-to for defining badges, the settings reference, the component reference), and the docs change that allows models in an optional app (https://github.com/django-mvp/django-mvp-community/issues/90, already under way).

### The components

The plan is the table above. No component gaps: every existing component used (`c-mask`, `c-icon`, `c-badge`, `c-progress`, `c-card`, `c-list`, `c-mvp.list.row`, `c-mvp.list.row.action`, `c-mvp.section`, `c-mvp.grid`, `c-mvp.page.list.empty`) did what was needed as it is. No new class, style or stylesheet. Ten new Cotton components, each justified in `.prototype/inventory.md`:

- `medal`, `tier`, `badge`, `list`, `progress`: the plan's components for one badge, a list of badges and a progress bar (feature 1 ships them; 2, 3 and 4 use them).
- `award_row`, `progress_row`, `account_card`: feature 2.
- `card`: feature 3.
- `featured`: feature 4.

The medal (icon in a hexagon) might be useful beyond badges, but nothing else needs it yet.

### The shared pieces

- **`PersonBadges`** (`contrib/badges/people.py`): one person's earned badges, grouped per badge with the top tier, featured, in progress, and the top tier per badge. Used by the Badges page (`views.py` `AccountBadgesView`), the page of every badge (`BadgeListView.get_context_data`), and the profile component (template tag `person_badges` in `templatetags/mvp_community_badges.py`). Feature 1 builds it; 2, 3 and 4 reuse it.
- **Tier ladder colours** (`definitions.py` `tier_infos`): names and colours for tiers that don't set them. Used by every component that draws a tier. Feature 1.
- **`badge_setting`** (`people.py`): reads `MVP_COMMUNITY_BADGES` with defaults. Belongs in a `conf.py` in the rebuild. Feature 1.
- **Row actions as hidden forms** (`award_row.html`): each action is a `type=submit` button with a `form` attribute pointing at a hidden form in the row, so it works from the menu, the sheet and with no script. Checked against the package: `c-mvp.list.row.action` takes `type` and `form` already, so nothing new is needed; feature 2.
- **Watching models** (`apps.py` `check_watched`): one receiver for every watched model, checks after commit. Feature 1.

### Duplication to remove

- `award_row.html` writes four near-identical hidden forms (feature, unfeature, hide, show); one form per choice with the value on the button (`name="on" value="1"`) halves it.
- `AwardChoiceView.post` has four branches each with its own message; a table of (choice, on) → (update, message) is shorter.
- `tier and not tier.only` is tested in `badge.html`, `award_row.html` and `progress.html`; a `TierInfo.shown` property says it once.
- `checker.py` calls `ContentType.objects.get_for_model` per object twice in `check_objects`.

### The look

Every file below is what Sam would approve; builds start from them.

| File | Feature | Lands in `main` at |
|---|---|---|
| `cotton/mvp_community/badges/medal.html`, `tier.html`, `badge.html`, `list.html`, `progress.html` | 1 | same path |
| `mvp_community/badges/account.html`, `cotton/mvp_community/badges/award_row.html`, `progress_row.html`, `account_card.html`, the overview card line in `mvp_community/templates/mvp/account/overview.html` | 2 | same path |
| `mvp_community/badges/list.html`, `cotton/mvp_community/badges/card.html` | 3 | same path |
| `cotton/mvp_community/badges/featured.html`, the line in `demo/templates/demo/followable.html` | 4 | same path |
| `contrib/badges/admin.py` | 5 | same path |

Screens for the look check, all on http://devserver:8150/ after the seed: `/account/badges/` as `regular.user` (earned at Bronze to Gold, two featured, Writer hidden, Night owl secret and earned, Popular post × 3, Founding member awarded by hand, three in progress) and as `regular.user2` (empty); `/badges/` as each and signed out; `/people/1/` and `/people/40/`; `/account/` for the card; the admin pages above as `staff.user`.

### The data model

All owned by feature 1.

- **`Badge`**: `slug` (unique), `origin` (code or admin), `name`, `description`, `icon` (admin badges only; code badges take them from their definition), `enabled`, `secret`, `award_count` (kept by every award and revoke, repaired by the sweep), `created`.
- **`Award`**: `user` (`AUTH_USER_MODEL`), `badge`, `tier` (position from 1), `content_type` + `object_id` (what it was earned for, per-object badges only), `awarded_at`, `awarded_by` (by hand only), `featured`, `hidden`. Unique on (user, badge, tier) when there's no object, and on (user, badge, content_type, object_id) when there is; index on (user, featured).
- **`Progress`**: `user`, `badge`, `value`, `updated`; unique on (user, badge).

The demo's `Post` and `Comment` (`demo/models.py`, migration `demo/0002_post_comment.py`) exist only so the demo badges have something to measure, with the Posts page at `/posts/`.

### Sam's decisions and design rules

- 2026-12-31: Sam approved the plan on the issue, and the name "badges".

### Faked or skipped

- **No tests, no docs, no changelog** (feature 1 to 6, each its own).
- **The icon names the package's templates use** (`badges`, `badges.secret`, `badges.featured`, `badges.unfeature`, `badges.hidden`, `badges.show`, `badges.earned`) are defined only in the demo's settings. The package has to ship defaults, the way the other optional features do (feature 1).
- **`check()` syncs every code badge to its row on each call** (one query per badge). The rebuild syncs once, after migrate, and keeps the rows in a cache per process (feature 1).
- **`badges_sweep` checks people one at a time** with no batching or progress output, and `award_count` is recounted with a `COUNT` after every award (feature 1).
- **Revoking a per-object badge loads all the person's awards of it into Python** (feature 1).
- **No translation files** were generated; every package string is marked for translation. The demo's badge names are plain strings (feature 1).
- **Accessibility was checked only by structure**: medals are `aria-hidden` with the name as text, the progress bar carries a text label, tiers are text as well as colour. No screen reader pass (features 2 to 4).
- **The demo seed is slow** (about two and a half minutes, SQLite waiting on disk); demo only.

### What it replaces

Nothing. The app is new and optional; nothing in the package is made obsolete. The overview template gains one line, drawn only when the badges app is installed.
