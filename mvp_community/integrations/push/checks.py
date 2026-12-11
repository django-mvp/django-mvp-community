"""The system check that guards the settings push cannot work without."""

from urllib.parse import urlsplit

from django.core.checks import Error, register
from django.core.checks import Warning as CheckWarning
from generic_notifications.registry import registry
from push_notifications.settings import PUSH_NOTIFICATIONS_SETTINGS

from .actions import MAX_ACTIONS, LinkAction

HINT = "See the push guide in the documentation for how to generate and set it."


@register()
def check_push_settings(app_configs, **kwargs):
    """Report each setting the push service needs that is empty.

    The library fills ``WP_PRIVATE_KEY`` and ``WP_CLAIMS`` with ``None`` when
    it loads, so this reads its settings dict and tests for an empty value
    rather than for a missing key.

    Args:
        app_configs: The app configs being checked, which this check ignores.
        **kwargs: The other arguments Django passes to a check.

    Returns:
        One error for each setting that is empty, naming it.
    """
    errors = []
    if not PUSH_NOTIFICATIONS_SETTINGS.get("WP_PRIVATE_KEY"):
        errors.append(
            Error(
                "PUSH_NOTIFICATIONS_SETTINGS has no WP_PRIVATE_KEY, so push "
                "cannot be sent or turned on.",
                hint=HINT,
                id="mvp_community.E002",
            )
        )
    claims = PUSH_NOTIFICATIONS_SETTINGS.get("WP_CLAIMS")
    if not claims or not claims.get("sub"):
        errors.append(
            Error(
                "PUSH_NOTIFICATIONS_SETTINGS has no WP_CLAIMS with a 'sub' "
                "contact, which push services require.",
                hint=HINT,
                id="mvp_community.E002",
            )
        )
    return errors


@register()
def check_push_actions(app_configs, **kwargs):
    """Warn about buttons a push cannot carry as the type names them.

    Browsers draw two buttons, so a type naming more has the rest dropped. A
    link button that opens another site would mark the notification read as
    it leaves the site. An address with a host is taken to be another site,
    and the site's own pages are given as paths. A link worked out per
    notification by a callable is not checked, because its address is only
    known when a push is sent.

    Args:
        app_configs: The app configs being checked, which this check ignores.
        **kwargs: The other arguments Django passes to a check.

    Returns:
        One warning for each type that names too many buttons, and one for
        each type with a link button to an address off the site.
    """
    warnings = []
    for notification_type in registry.get_all_types():
        actions = getattr(notification_type, "push_actions", None) or []
        if len(actions) > MAX_ACTIONS:
            warnings.append(
                CheckWarning(
                    f"The notification type {notification_type.__name__} names "
                    f"{len(actions)} push buttons, and browsers draw {MAX_ACTIONS}. "
                    "Only the first two are sent.",
                    obj=notification_type,
                    id="mvp_community.W001",
                )
            )
        if any(
            isinstance(action, LinkAction)
            and isinstance(action.url, str)
            and urlsplit(action.url).netloc
            for action in actions
        ):
            warnings.append(
                CheckWarning(
                    f"A push button of {notification_type.__name__} opens an "
                    "address with a host, which is taken to be off the site.",
                    hint="Link to a page of the site, as a path such as /people/.",
                    obj=notification_type,
                    id="mvp_community.W002",
                )
            )
    return warnings
