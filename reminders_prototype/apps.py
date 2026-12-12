"""Prototype: reminders on a person's own schedule. Never merged; see PROTOTYPE.md."""

import os
import threading
import time

from django.apps import AppConfig


def ticker():
    """Deliver due reminders once a minute, as cron would in a real project."""
    from django.db import close_old_connections

    from .delivery import send_due

    while True:
        time.sleep(60 - time.time() % 60 + 1)
        close_old_connections()
        try:
            send_due()
        except Exception as error:  # the prototype must never kill the dev server
            print(f"reminders ticker: {error!r}")


class RemindersPrototypeConfig(AppConfig):
    """Registers the menu entry and, on the dev server, the minute ticker."""

    default_auto_field = "django.db.models.BigAutoField"
    name = "reminders_prototype"
    verbose_name = "Reminders (prototype)"

    def ready(self):
        """Add the Account Center entry and start the ticker in the serving process."""
        from . import menus  # noqa: F401

        if os.environ.get("DEMO_REMINDER_TICKER") and os.environ.get("RUN_MAIN") == "true":
            threading.Thread(target=ticker, daemon=True, name="reminders").start()
