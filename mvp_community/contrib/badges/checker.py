"""Checking who has earned what, and keeping the rows in step with the code."""

from __future__ import annotations

from dataclasses import dataclass, field

from django.contrib.auth import get_user_model
from django.contrib.contenttypes.models import ContentType

from .definitions import BadgeDefinition
from .models import Award, Badge, Progress
from .registry import registry


@dataclass
class CheckResult:
    """What one check or sweep changed."""

    awarded: list = field(default_factory=list)
    revoked: int = 0

    def add(self, other: CheckResult) -> None:
        """Add another result's changes to this one."""
        self.awarded += other.awarded
        self.revoked += other.revoked


class BadgeChecker:
    """Measures people against the badges defined in code, and awards what they reached.

    A project calls ``check`` where something happens, such as after a post is
    saved; a badge's ``watches`` call it on its own. ``sweep`` checks everyone.
    """

    def sync(self) -> dict[str, Badge]:
        """Make sure every badge defined in code has its row, and return them by slug."""
        rows = {}
        for definition in registry.all():
            row, created = Badge.objects.get_or_create(
                slug=definition.slug,
                defaults={"origin": Badge.Origin.CODE, "secret": definition.secret},
            )
            if not created and (row.origin, row.secret) != (
                Badge.Origin.CODE,
                definition.secret,
            ):
                row.origin = Badge.Origin.CODE
                row.secret = definition.secret
                row.save(update_fields=["origin", "secret"])
            rows[definition.slug] = row
        return rows

    def check(self, user, definitions=None, backfill=False) -> CheckResult:
        """Check one person against the badges defined in code.

        Args:
            user: The person.
            definitions: The badges to check. Empty checks every one.
            backfill: True from the sweep, so the awards are not announced as new.

        Returns:
            What changed.
        """
        result = CheckResult()
        if user is None or not getattr(user, "pk", None):
            return result
        rows = self.sync()
        for definition in definitions or registry.all():
            badge = rows[definition.slug]
            if not badge.enabled:
                continue
            if definition.per_object:
                result.add(self.check_objects(user, definition, badge, backfill))
            else:
                result.add(self.check_tiers(user, definition, badge, backfill))
        return result

    def check_tiers(self, user, definition: BadgeDefinition, badge: Badge, backfill):
        """Measure a person, store the value, and award every tier reached."""
        result = CheckResult()
        value = max(int(definition.measure(user)), 0)
        Progress.objects.update_or_create(
            user=user, badge=badge, defaults={"value": value}
        )
        held = set(
            Award.objects.filter(user=user, badge=badge).values_list("tier", flat=True)
        )
        for tier in definition.get_tiers():
            if value >= tier.threshold and tier.number not in held:
                award = Award.objects.grant(user, badge, tier.number, backfill=backfill)
                if award:
                    result.awarded.append(award)
        if definition.revocable:
            reached = [t.number for t in definition.get_tiers() if value >= t.threshold]
            lost = Award.objects.filter(user=user, badge=badge).exclude(
                tier__in=reached
            )
            result.revoked += lost.count()
            lost.revoke()
        return result

    def check_objects(self, user, definition: BadgeDefinition, badge: Badge, backfill):
        """Award a once-per-object badge for each object that earns it."""
        result = CheckResult()
        earned = list(definition.objects(user))
        keys = {(ContentType.objects.get_for_model(o).pk, str(o.pk)) for o in earned}
        held = set(
            Award.objects.filter(user=user, badge=badge).values_list(
                "content_type_id", "object_id"
            )
        )
        for obj in earned:
            if (ContentType.objects.get_for_model(obj).pk, str(obj.pk)) not in held:
                award = Award.objects.grant(user, badge, 1, obj=obj, backfill=backfill)
                if award:
                    result.awarded.append(award)
        Progress.objects.update_or_create(
            user=user, badge=badge, defaults={"value": len(earned)}
        )
        if definition.revocable:
            lost_ids = [
                award.pk
                for award in Award.objects.filter(user=user, badge=badge)
                if (award.content_type_id, award.object_id) not in keys
            ]
            result.revoked += len(lost_ids)
            Award.objects.filter(pk__in=lost_ids).revoke()
        return result

    def sweep(self) -> CheckResult:
        """Check everyone against every badge, then repair every badge's count."""
        result = CheckResult()
        for user in get_user_model()._default_manager.iterator():
            result.add(self.check(user, backfill=True))
        for badge in Badge.objects.all():
            badge.recount()
        return result
