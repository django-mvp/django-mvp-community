"""One person's badges, gathered the way the pages show them."""

from __future__ import annotations

from dataclasses import dataclass, field
from functools import cached_property

from django.conf import settings

from .definitions import TierInfo
from .models import Award, Badge, Progress

DEFAULTS = {"featured_limit": 3, "list_url": "badges"}


def badge_setting(name: str):
    """Return one of the ``MVP_COMMUNITY_BADGES`` settings, or its default."""
    return getattr(settings, "MVP_COMMUNITY_BADGES", {}).get(name, DEFAULTS[name])


@dataclass
class EarnedBadge:
    """A badge one person holds: its highest tier, when, and their choices for it."""

    badge: Badge
    awards: list = field(default_factory=list)
    value: int | None = None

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
        """Whether the badge is on the person's profile."""
        return any(award.featured for award in self.awards)

    @property
    def hidden(self) -> bool:
        """Whether the person keeps the badge off their profile."""
        return all(award.hidden for award in self.awards)

    @property
    def times(self) -> int:
        """How many times a once-per-object badge was earned; 1 for any other badge."""
        return len(self.awards) if self.badge.per_object else 1

    @property
    def earned_for(self) -> list:
        """What a once-per-object badge was earned for, newest first."""
        awards = sorted(self.awards, key=lambda award: award.awarded_at, reverse=True)
        return [award.earned_for for award in awards if award.earned_for is not None]

    @property
    def awarded_by(self):
        """Who awarded it by hand, if anyone."""
        return self.top.awarded_by

    @property
    def next_tier(self) -> TierInfo | None:
        """Return the next tier to reach, or None at the top or for a per-object badge."""
        if self.badge.per_object:
            return None
        held = self.top.tier
        return next((t for t in self.badge.tiers if t.number > held), None)


@dataclass
class BadgeInProgress:
    """A badge one person has not earned yet but has started on."""

    badge: Badge
    value: int
    next_tier: TierInfo


class PersonBadges:
    """Everything one person has earned, and is working towards."""

    def __init__(self, user):
        """Gather for one person."""
        self.user = user

    @cached_property
    def progress(self) -> dict[int, int]:
        """Return the person's measured value per badge."""
        if not getattr(self.user, "pk", None):
            return {}
        return dict(
            Progress.objects.filter(user=self.user).values_list("badge_id", "value")
        )

    @cached_property
    def earned(self) -> list[EarnedBadge]:
        """Return each badge the person holds, newest first."""
        if not getattr(self.user, "pk", None):
            return []
        by_badge: dict[int, EarnedBadge] = {}
        awards = (
            Award.objects.filter(user=self.user, badge__enabled=True)
            .select_related("badge", "awarded_by", "content_type")
            .prefetch_related("earned_for")
        )
        for award in awards:
            entry = by_badge.setdefault(
                award.badge_id,
                EarnedBadge(badge=award.badge, value=self.progress.get(award.badge_id)),
            )
            entry.awards.append(award)
        return sorted(by_badge.values(), key=lambda e: e.earned_at, reverse=True)

    @property
    def featured(self) -> list[EarnedBadge]:
        """Return the badges the person features, highest tier first."""
        return [entry for entry in self.earned if entry.featured and not entry.hidden]

    @property
    def featured_limit(self) -> int:
        """How many badges a person can feature."""
        return badge_setting("featured_limit")

    @property
    def can_feature_more(self) -> bool:
        """Whether the person can feature another badge."""
        return len(self.featured) < self.featured_limit

    @cached_property
    def in_progress(self) -> list[BadgeInProgress]:
        """Return the badges started but not earned, closest to earning first.

        A secret badge is left out: showing it would give it away.
        """
        held = {entry.badge.pk for entry in self.earned}
        started = []
        badges = Badge.objects.filter(
            enabled=True, secret=False, pk__in=list(self.progress)
        ).exclude(pk__in=held)
        for badge in badges:
            value = self.progress.get(badge.pk, 0)
            if not value or badge.per_object:
                continue
            first = badge.tiers[0]
            started.append(BadgeInProgress(badge=badge, value=value, next_tier=first))
        return sorted(
            started, key=lambda b: b.value / b.next_tier.threshold, reverse=True
        )

    @cached_property
    def top_tiers(self) -> dict[int, TierInfo]:
        """Return the person's highest tier per badge."""
        return {entry.badge.pk: entry.tier for entry in self.earned}
