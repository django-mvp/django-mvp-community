"""Signals sent when a person earns a badge or loses one.

Both send ``award``. ``badge_awarded`` also sends ``backfill``: true when the
award was found by ``badges_sweep`` rather than earned just now, so a receiver
can stay quiet about badges earned long ago.
"""

from django.dispatch import Signal

badge_awarded = Signal()
badge_revoked = Signal()
