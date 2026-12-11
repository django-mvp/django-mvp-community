"""Management command that sets up the push and email-timing prototype's two accounts."""

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.core.management.base import BaseCommand, CommandError
from generic_notifications.models import (
    Notification,
    NotificationFrequencyPreference,
    NotificationTypeChannelPreference,
)

PASSWORD = "password"
EMPTY = "regular.user2@example.com"


class Command(BaseCommand):
    """Give regular.user notifications of every kind and regular.user2 none at all."""

    help = "Seed the push prototype: regular.user with history, regular.user2 empty."

    def handle(self, *args, **options):
        """Refuse unless DEBUG is on, then reseed both accounts."""
        if not settings.DEBUG:
            raise CommandError("seed_push_prototype only runs with DEBUG on.")
        call_command("seed_demo")
        call_command("seed_notifications")
        call_command("seed_push")
        users = get_user_model().objects
        regular = users.get(email="regular.user@example.com")
        # A digest saved for the reminders before they became as-it-happens:
        # the page must not offer it, and the email must not wait for it.
        NotificationFrequencyPreference.objects.update_or_create(
            user=regular,
            notification_type="appointment_reminder",
            defaults={"frequency": "daily"},
        )
        model = get_user_model()
        empty, _ = users.get_or_create(
            **{model.USERNAME_FIELD: EMPTY}, defaults={"email": EMPTY}
        )
        empty.set_password(PASSWORD)
        empty.save()
        Notification.objects.filter(recipient=empty).delete()
        NotificationTypeChannelPreference.objects.filter(user=empty).delete()
        NotificationFrequencyPreference.objects.filter(user=empty).delete()
        self.stdout.write(f"  regular.user has history, {EMPTY} has none")
