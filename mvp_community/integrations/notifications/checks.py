"""The system check that guards against naming the library's email channel."""

from django.conf import settings
from django.core.checks import Error, register
from django.core.checks import Warning as CheckWarning
from generic_notifications.channels import EmailChannel
from generic_notifications.registry import registry

from .channels import NotificationEmailChannel, email_is_realtime_only

REALTIME_ICON = "notifications.realtime"


@register()
def check_email_channel_named(app_configs, **kwargs):
    """Report each notification type that names the library's email channel.

    django-generic-notifications compares channel classes by identity, so a
    type naming its ``EmailChannel`` stops matching once this package's
    channel is registered under ``email``.

    Args:
        app_configs: The app configs being checked, which this check ignores.
        **kwargs: The other arguments Django passes to a check.

    Returns:
        One error for each type that names the library's class.
    """
    try:
        registered = registry.get_channel("email")
    except KeyError:
        return []
    if not issubclass(registered, NotificationEmailChannel):
        return []
    return [
        Error(
            f"The notification type {notification_type.__name__} names "
            "generic_notifications.channels.EmailChannel, which is not the "
            "registered email channel.",
            hint=(
                "Name mvp_community.integrations.notifications.channels."
                "NotificationEmailChannel instead."
            ),
            obj=notification_type,
            id="mvp_community.E001",
        )
        for notification_type in registry.get_all_types()
        if any(
            channel is EmailChannel
            for channel in [
                *notification_type.required_channels,
                *(notification_type.default_channels or []),
            ]
        )
    ]


def realtime_icon_registered():
    """Say whether the icon beside "Always as it happens" is in ``EASY_ICONS``.

    Returns:
        True when any renderer registers ``notifications.realtime``.
    """
    return any(
        REALTIME_ICON in renderer.get("icons", {})
        for renderer in getattr(settings, "EASY_ICONS", {}).values()
    )


@register()
def check_realtime_icon(app_configs, **kwargs):
    """Warn when the icon beside "Always as it happens" is not registered.

    The preferences page draws it for every type whose email is sent at once,
    and leaves it out when it is not registered. A project that upgraded from a
    version before the icon existed has not registered it.

    Args:
        app_configs: The app configs being checked, which this check ignores.
        **kwargs: The other arguments Django passes to a check.

    Returns:
        One warning when a type's email is sent at once and the icon is not
        registered, otherwise none.
    """
    try:
        email_registered = issubclass(
            registry.get_channel("email"), NotificationEmailChannel
        )
    except KeyError:
        email_registered = False
    if not email_registered or not any(
        email_is_realtime_only(notification_type)
        for notification_type in registry.get_all_types()
    ):
        return []
    if not realtime_icon_registered():
        return [
            CheckWarning(
                f"The icon {REALTIME_ICON!r} is not registered in EASY_ICONS.",
                hint=(
                    "Register it beside the other notification icons, such as "
                    f'"{REALTIME_ICON}": "bi bi-lightning-charge".'
                ),
                id="mvp_community.W003",
            )
        ]
    return []
