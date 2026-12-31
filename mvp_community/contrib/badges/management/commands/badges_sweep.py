"""Check everyone against every badge."""

from django.core.management.base import BaseCommand

from mvp_community.contrib.badges.checker import BadgeChecker


class Command(BaseCommand):
    """Award what people reached before a badge existed, and repair the counts."""

    help = (
        "Check every person against every badge: award what they have reached, "
        "take back what a revocable badge no longer measures (never an award made "
        "by hand), and recount the people holding each badge."
    )

    def handle(self, *args, **options):
        """Run the sweep and report what it added and took back.

        Args:
            *args: Unused.
            **options: The command's options, with ``verbosity``.
        """

        def report_chunk(size, done):
            self.stdout.write(
                f"Checked {size} people: awarded {len(done.awarded)}, "
                f"took back {done.revoked}."
            )

        on_chunk = report_chunk if options["verbosity"] >= 2 else None
        result = BadgeChecker().sweep(on_chunk=on_chunk)
        self.stdout.write(f"Awarded {len(result.awarded)}, took back {result.revoked}.")
