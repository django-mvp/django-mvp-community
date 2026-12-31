"""Check everyone against every badge: backfill, revoke, and repair the counts."""

from django.core.management.base import BaseCommand

from mvp_community.contrib.badges.checker import BadgeChecker


class Command(BaseCommand):
    """Run the sweep and say what it changed."""

    help = (
        "Check everyone against every badge defined in code. Awards what was missed, "
        "takes back revocable badges that no longer apply, and repairs the counts."
    )

    def handle(self, *args, **options):
        """Sweep, then report."""
        result = BadgeChecker().sweep()
        self.stdout.write(
            self.style.SUCCESS(
                f"Awarded {len(result.awarded)}, revoked {result.revoked}, counts repaired."
            )
        )
