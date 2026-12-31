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
