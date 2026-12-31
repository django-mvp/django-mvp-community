"""One person's badges, gathered the way the pages show them."""

from __future__ import annotations

from dataclasses import dataclass, field
from functools import cached_property

from django.db.models import Max

from . import conf
from .definitions import TierInfo
from .models import Award, Badge, Progress


@dataclass
class EarnedBadge:
    """A badge one person holds: its highest tier, when, and their choices for it.

    Attributes:
        badge: The badge.
        awards: Every award of the badge the person holds, one per tier, or one
            per tier and object for a badge earned once per object.
        value: The number the badge last measured for the person, 0 when it has
            measured none.
    """

    badge: Badge
    awards: list[Award] = field(default_factory=list)
    value: int = 0

    @property
    def top(self) -> Award:
        """Return the award of the highest tier, the newest when equal."""
        return max(self.awards, key=lambda award: (award.tier, award.awarded_at))

    @property
    def tier(self) -> TierInfo | None:
        """Return the highest tier held."""
        return self.top.tier_info

    @property
    def earned_at(self):
        """Return when the highest tier was earned."""
        return self.top.awarded_at

    @property
    def featured(self) -> bool:
        """Whether any award of the badge is featured."""
        return any(award.featured for award in self.awards)

    @property
    def hidden(self) -> bool:
        """Whether every award of the badge is hidden."""
        return all(award.hidden for award in self.awards)

    @property
    def times(self) -> int:
        """How often a badge earned once per object was earned; 1 for any other."""
        return len(self.awards) if self.badge.per_object else 1

    @property
    def earned_for(self) -> list:
        """Return what a badge earned once per object was earned for, newest first."""
        awards = sorted(self.awards, key=lambda award: award.awarded_at, reverse=True)
        return [award.earned_for for award in awards if award.earned_for is not None]

    @property
    def awarded_by(self):
        """Return who awarded the highest tier by hand, or None."""
        return self.top.awarded_by

    @property
    def next_tier(self) -> TierInfo | None:
        """Return the next tier to reach, or None at the top and for per-object."""
        if self.badge.per_object:
            return None
        held = self.top.tier
        return next((tier for tier in self.badge.tiers if tier.number > held), None)


@dataclass
class BadgeInProgress:
    """A badge a person has started on and holds no tier of.

    Attributes:
        badge: The badge.
        value: The number the badge last measured for the person.
        next_tier: The tier they are heading for, the badge's first.
    """

    badge: Badge
    value: int
    next_tier: TierInfo


class PersonBadges:
    """Everything one person has earned and is working towards.

    Each property runs a fixed number of queries however many badges, awards
    and objects there are, and none for a person without a key, such as an
    anonymous visitor.
    """

    def __init__(self, user, viewer=None):
        """Gather for one person.

        Args:
            user: The person, signed in or not.
            viewer: Whoever is looking at the person's badges, for the readings
                that depend on who looks. None reads as a signed-out visitor.
        """
        self.user = user
        self.viewer = viewer

    @property
    def has_key(self) -> bool:
        """Whether the person is stored, so there is something to look up."""
        return getattr(self.user, "pk", None) is not None

    @cached_property
    def earned(self) -> list[EarnedBadge]:
        """Return each enabled badge the person holds once, newest first.

        Returns:
            One ``EarnedBadge`` per badge, ordered by when its highest tier was
            earned.
        """
        if not self.has_key:
            return []
        awards = (
            Award.objects.filter(user=self.user, badge__enabled=True)
            .select_related("badge", "awarded_by")
            .prefetch_related("earned_for")
        )
        by_badge: dict[int, EarnedBadge] = {}
        for award in awards:
            entry = by_badge.setdefault(award.badge_id, EarnedBadge(badge=award.badge))
            entry.awards.append(award)
        values = dict(
            Progress.objects.filter(
                user=self.user, badge__in=list(by_badge)
            ).values_list("badge_id", "value")
        )
        for badge_id, entry in by_badge.items():
            entry.value = values.get(badge_id, 0)
        return sorted(
            by_badge.values(),
            key=lambda entry: (entry.earned_at, entry.badge.pk),
            reverse=True,
        )

    def featured(self, viewer) -> list[EarnedBadge]:
        """Return the badges the person features that ``viewer`` may see.

        A secret badge is left out unless the viewer is the person or holds it.

        Args:
            viewer: Whoever is looking, signed in or not.

        Returns:
            The featured badges that are not hidden.
        """
        shown = [entry for entry in self.earned if entry.featured and not entry.hidden]
        secret = {entry.badge.pk for entry in shown if entry.badge.secret}
        if not secret or self.is_the_person(viewer):
            return shown
        held = set()
        if getattr(viewer, "pk", None) is not None:
            held = set(
                Award.objects.filter(user=viewer, badge__in=secret).values_list(
                    "badge_id", flat=True
                )
            )
        return [
            entry
            for entry in shown
            if entry.badge.pk not in secret or entry.badge.pk in held
        ]

    @property
    def featured_to_viewer(self) -> list[EarnedBadge]:
        """Return the featured badges the viewer may see, for a template."""
        return self.featured(self.viewer)

    @property
    def viewer_is_the_person(self) -> bool:
        """Whether the viewer is the person gathered for, for a template."""
        return self.is_the_person(self.viewer)

    def is_the_person(self, viewer) -> bool:
        """Whether the viewer is the person gathered for.

        Args:
            viewer: Whoever is looking, signed in or not.

        Returns:
            True when both are the same stored person.
        """
        return self.has_key and getattr(viewer, "pk", None) == self.user.pk

    @property
    def featured_limit(self) -> int:
        """How many badges a person can feature."""
        return int(conf.setting("featured_limit"))

    @property
    def can_feature_more(self) -> bool:
        """Whether the person can feature another badge."""
        return len(self.featured(self.user)) < self.featured_limit

    @cached_property
    def in_progress(self) -> list[BadgeInProgress]:
        """Return the badges started but not earned, closest to earning first.

        Secret badges and badges earned once per object are left out.

        Returns:
            One ``BadgeInProgress`` per badge, ordered by how near the first
            tier is.
        """
        if not self.has_key:
            return []
        started = (
            Progress.objects.filter(
                user=self.user,
                value__gt=0,
                badge__enabled=True,
                badge__secret=False,
            )
            .exclude(badge__awards__user=self.user)
            .select_related("badge")
        )
        items = [
            BadgeInProgress(
                badge=row.badge, value=row.value, next_tier=row.badge.tiers[0]
            )
            for row in started
            if not row.badge.per_object
        ]
        return sorted(
            items,
            key=lambda item: (-item.value / item.next_tier.threshold, item.badge.slug),
        )

    @cached_property
    def top_tiers(self) -> dict[int, TierInfo]:
        """Return the person's highest tier of each enabled badge they hold.

        It reads the awards by itself, so a page that needs only the tiers does
        not load every award.

        Returns:
            Each badge's primary key mapped to the highest tier held.
        """
        if not self.has_key:
            return {}
        badges = Badge.objects.filter(enabled=True, awards__user=self.user).annotate(
            top=Max("awards__tier")
        )
        tiers = {badge.pk: badge.tier(badge.top) for badge in badges}
        return {pk: tier for pk, tier in tiers.items() if tier is not None}
