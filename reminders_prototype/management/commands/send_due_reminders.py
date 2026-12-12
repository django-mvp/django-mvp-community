"""Send every reminder that is due. Run it once a minute."""

from django.core.management.base import BaseCommand

from reminders_prototype.delivery import send_due


class Command(BaseCommand):
    """Send due reminders."""

    help = "Send every reminder that is due. Run once a minute."

    def handle(self, *args, **options):
        """Send them and say how many."""
        results = send_due()
        self.stdout.write(f"{len(results)} reminder moments handled")
