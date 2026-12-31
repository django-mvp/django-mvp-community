"""Keeping stored badges in step with the code, and measuring people against them."""

from __future__ import annotations

import logging
from collections import defaultdict
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field
from itertools import batched

from django.contrib.auth import get_user_model
from django.contrib.contenttypes.models import ContentType
from django.db.models import Count, Model, Q

from .definitions import BadgeDefinition
from .models import Award, Badge, Progress
from .registry import registry

logger = logging.getLogger(__name__)


@dataclass
class CheckResult:
    """What a check did.

    Attributes:
        awarded: The awards it made.
        revoked: How many awards it took back.
    """

    awarded: list[Award] = field(default_factory=list)
    revoked: int = 0


class BadgeChecker:
    """Keeps the stored badges in step with the code, and measures people."""

    def sync(self) -> dict[str, Badge]:
        """Give every badge defined in code its row, and keep the row in step.

        A row's ``enabled`` is staff's to change and is never touched. A row staff
        made in the admin under the slug of a badge in the code is left as it is,
        with a warning, and that definition is not checked.

        Returns:
            The rows of the badges defined in code, by slug.
        """
        rows = {}
        for definition in registry.all():
            wanted = {
                "origin": Badge.Origin.CODE,
                "name": str(definition.name),
                "description": str(definition.description),
                "icon": definition.icon,
                "secret": definition.secret,
            }
            row = Badge.objects.get_or_create(slug=definition.slug, defaults=wanted)[0]
            if row.origin != Badge.Origin.CODE:
                logger.warning(
                    "The badge %r defined in code has the slug of a badge made in the "
                    "admin, so the definition is ignored. Rename one of them.",
                    definition.slug,
                )
                continue
            changed = [f for f, value in wanted.items() if getattr(row, f) != value]
            if changed:
                for field in changed:
                    setattr(row, field, wanted[field])
                row.save(update_fields=changed)
            rows[definition.slug] = row
        return rows

    def sweep(
        self,
        chunk_size: int = 500,
        on_chunk: Callable[[int, CheckResult], None] | None = None,
    ) -> CheckResult:
        """Check everyone against every badge, then recount every badge.

        The rows are made first, so a badge added to the code is checked too.
        Awards the sweep adds are announced as found by the sweep. A second run
        adds and takes back nothing, and changes no count or progress.

        Args:
            chunk_size: How many people are read and checked together.
            on_chunk: Called after each chunk with its size and what the chunk
                added and took back.

        Returns:
            The awards made and the number taken back, over everyone.
        """
        self.sync()
        total = CheckResult()
        people = get_user_model()._default_manager.order_by("pk").iterator(chunk_size)
        for chunk in batched(people, chunk_size):
            done = self.check_many(chunk, backfill=True)
            total.awarded.extend(done.awarded)
            total.revoked += done.revoked
            if on_chunk:
                on_chunk(len(chunk), done)
        self.recount()
        return total

    def recount(self) -> None:
        """Store how many people hold each badge, where the stored count differs."""
        badges = Badge.objects.annotate(people=Count("awards__user", distinct=True))
        for badge in badges:
            if badge.award_count != badge.people:
                Badge.objects.filter(pk=badge.pk).update(award_count=badge.people)

    def check(
        self,
        user,
        definitions: Iterable[BadgeDefinition] | None = None,
        backfill: bool = False,
    ) -> CheckResult:
        """Measure one person against the badges, awarding every tier reached.

        Args:
            user: The person.
            definitions: The badges to check. Empty checks every one defined.
            backfill: True when the sweep found the awards rather than the
                person earning them just now.

        Returns:
            The awards made and the number taken back.
        """
        return self.check_many([user], definitions, backfill)

    def check_many(
        self,
        users: Iterable,
        definitions: Iterable[BadgeDefinition] | None = None,
        backfill: bool = False,
    ) -> CheckResult:
        """Measure a chunk of people against the badges.

        The rows of the badges checked are read in one query, and the awards and
        progress of the whole chunk in two more. A person with no key, a badge
        with no row yet, a badge staff turned off and a badge whose slug is a
        badge staff made in the admin are skipped.

        Args:
            users: The people.
            definitions: The badges to check. None checks every one defined.
            backfill: True when the sweep found the awards rather than the
                people earning them just now.

        Returns:
            The awards made and the number taken back.
        """
        result = CheckResult()
        people = [user for user in users if getattr(user, "pk", None) is not None]
        wanted = registry.all() if definitions is None else list(definitions)
        rows = {
            row.slug: row
            for row in Badge.objects.filter(
                slug__in=[d.slug for d in wanted],
                origin=Badge.Origin.CODE,
                enabled=True,
            )
        }
        checked = [(d, rows[d.slug]) for d in wanted if d.slug in rows]
        if not people or not checked:
            return result
        person_ids = [user.pk for user in people]
        badge_ids = [row.pk for _, row in checked]
        held = defaultdict(list)
        for award in Award.objects.filter(user__in=person_ids, badge__in=badge_ids):
            held[(award.user_id, award.badge_id)].append(award)
        progress = {
            (p.user_id, p.badge_id): p
            for p in Progress.objects.filter(user__in=person_ids, badge__in=badge_ids)
        }
        taken: list[int] = []
        for user in people:
            for definition, row in checked:
                mine = held[(user.pk, row.pk)]
                if definition.per_object:
                    value = self.check_objects(
                        user, definition, row, mine, backfill, result
                    )
                else:
                    value = self.check_tiers(
                        user, definition, row, mine, backfill, result, taken
                    )
                self.store_progress(user, row, value, progress.get((user.pk, row.pk)))
        if taken:
            result.revoked += Award.objects.filter(pk__in=taken).revoke()
        return result

    def check_tiers(self, user, definition, row, held, backfill, result, taken) -> int:
        """Award the tiers a person has reached and note those no longer reached.

        Args:
            user: The person.
            definition: The badge's definition.
            row: The badge's row.
            held: The awards the person holds of the badge.
            backfill: True when the sweep found the awards.
            result: Collects the awards made.
            taken: Collects the keys of awards a revocable badge takes back.

        Returns:
            What the badge measured, never below 0.
        """
        value = max(int(definition.measure(user)), 0)
        reached = {t.number for t in definition.get_tiers() if value >= t.threshold}
        mine = [award for award in held if award.object_id is None]
        have = {award.tier for award in mine}
        for number in sorted(reached - have):
            award = Award.objects.grant(user, row, tier=number, backfill=backfill)
            if award is not None:
                result.awarded.append(award)
        if definition.revocable:
            taken.extend(a.pk for a in mine if a.tier not in reached and not a.by_hand)
        return value

    def check_objects(self, user, definition, row, held, backfill, result) -> int:
        """Award a badge earned once per object for each object not yet awarded.

        A revocable badge takes back the person's awards for objects no longer
        returned, other than awards made by hand. They are selected by one query
        and handed to ``revoke``, so only they are loaded.

        Args:
            user: The person.
            definition: The badge's definition.
            row: The badge's row.
            held: The awards the person holds of the badge.
            backfill: True when the sweep found the awards.
            result: Collects the awards made and the number taken back.

        Returns:
            How many objects the badge returned.
        """
        returned: dict[tuple[int, str], Model] = {}
        for obj in definition.objects(user):
            content_type = ContentType.objects.get_for_model(obj)
            returned.setdefault((content_type.pk, str(obj.pk)), obj)
        have = {(a.content_type_id, a.object_id) for a in held}
        for key, obj in returned.items():
            if key not in have:
                award = Award.objects.grant(user, row, obj=obj, backfill=backfill)
                if award is not None:
                    result.awarded.append(award)
        if definition.revocable:
            ids_by_type = defaultdict(list)
            for content_type_id, object_id in returned:
                ids_by_type[content_type_id].append(object_id)
            still_returned = Q()
            for content_type_id, ids in ids_by_type.items():
                still_returned |= Q(content_type=content_type_id, object_id__in=ids)
            revoking = Award.objects.filter(
                user=user, badge=row, by_hand=False, object_id__isnull=False
            ).exclude(still_returned)
            result.revoked += revoking.revoke()
        return len(returned)

    def store_progress(self, user, row, value: int, stored: Progress | None) -> None:
        """Store how far a person is, when it changed.

        A person with no row yet is at 0.

        Args:
            user: The person.
            row: The badge's row.
            value: What the badge measured.
            stored: The person's progress row, or None.
        """
        if (stored.value if stored else 0) != value:
            Progress.objects.update_or_create(
                user=user, badge=row, defaults={"value": value}
            )
