"""How a badge is defined in code: its tiers and what it measures."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, ClassVar

from django.utils.translation import gettext_lazy as _

# The colours a badge's tiers take, from its highest tier down, so the top tier
# of every badge looks the same. A badge with one tier is "primary".
TIER_VARIANTS_FROM_TOP = ["warning", "info", "secondary", "neutral"]


@dataclass(frozen=True)
class Tier:
    """One level of a badge: the number to reach, and how it is named and coloured.

    Attributes:
        threshold: The number ``measure`` has to reach.
        name: Shown beside the tier's colour, so a tier is never told apart by
            colour alone. Empty gives "Tier 2" and the like.
        variant: A daisyUI colour. Empty takes the badge's ladder.
    """

    threshold: int
    name: Any = ""
    variant: str = ""


@dataclass(frozen=True)
class TierInfo:
    """A tier as a page draws it: its position, name, threshold and colour."""

    number: int
    threshold: int
    name: Any
    variant: str
    only: bool

    def __str__(self):
        """Return the tier's name."""
        return str(self.name)

    @property
    def shown(self) -> bool:
        """Whether the tier is worth showing: the badge has more than one."""
        return not self.only


class BadgeDefinition:
    """A badge a project defines in code, in an app's ``badges.py``.

    Subclass it, set ``slug``, ``name`` and ``tiers``, write ``measure``, and
    register it with ``@badges.register``. The slug ties it to its row, so it
    never changes once people have earned the badge.

    A badge earned once per object, such as once per post, sets ``per_object``
    and writes ``objects`` instead of ``measure``.
    """

    slug: ClassVar[str] = ""
    name: ClassVar[Any] = ""
    description: ClassVar[Any] = ""
    icon: ClassVar[str] = "badges"
    tiers: ClassVar[list[int | Tier]] = [1]
    secret: ClassVar[bool] = False
    per_object: ClassVar[bool] = False
    revocable: ClassVar[bool] = False
    # Models whose save or delete re-checks this badge, each with the path from
    # the model to the person it is about, such as {Comment: "author"}.
    watches: ClassVar[dict[type, str]] = {}

    def measure(self, user) -> int:
        """Return the number the tiers are checked against, such as posts written.

        Args:
            user: The person to measure.

        Returns:
            The person's number.

        Raises:
            NotImplementedError: When the badge does not write it.
        """
        raise NotImplementedError(f"{type(self).__name__} needs measure().")

    def objects(self, user):
        """Return what a ``per_object`` badge is earned for, such as each popular post.

        Args:
            user: The person to check.

        Returns:
            An iterable of model instances.

        Raises:
            NotImplementedError: When the badge does not write it.
        """
        raise NotImplementedError(f"{type(self).__name__} needs objects().")

    def get_tiers(self) -> list[TierInfo]:
        """Return the tiers, lowest first, each with a name and a colour.

        Returns:
            One ``TierInfo`` per tier.
        """
        tiers = [t if isinstance(t, Tier) else Tier(threshold=t) for t in self.tiers]
        tiers.sort(key=lambda tier: tier.threshold)
        return tier_infos(tiers)

    def users_for(self, instance) -> list:
        """Return the people a saved or deleted watched object is about.

        Args:
            instance: The watched object.

        Returns:
            The person the badge's path leads to, or nobody when the model is
            not watched or the path ends at nothing.
        """
        if type(instance) not in self.watches:
            return []
        target = instance
        for part in self.watches[type(instance)].split("__"):
            target = getattr(target, part, None)
            if target is None:
                return []
        return [target]


def tier_infos(tiers: list[Tier]) -> list[TierInfo]:
    """Name and colour each tier of a badge.

    Args:
        tiers: The badge's tiers, lowest first.

    Returns:
        One ``TierInfo`` per tier.
    """
    count = len(tiers)
    infos = []
    for number, tier in enumerate(tiers, start=1):
        if tier.variant:
            variant = tier.variant
        elif count == 1:
            variant = "primary"
        else:
            from_top = count - number
            variant = TIER_VARIANTS_FROM_TOP[
                min(from_top, len(TIER_VARIANTS_FROM_TOP) - 1)
            ]
        name = tier.name or (_("Tier %(number)s") % {"number": number})
        infos.append(
            TierInfo(
                number=number,
                threshold=tier.threshold,
                name=name,
                variant=variant,
                only=count == 1,
            )
        )
    return infos
