"""The channel that delivers a notification as a web push."""

import json
import logging

import requests
from django.conf import settings
from django.templatetags.static import static
from django.urls import reverse
from django.utils import translation
from django.utils.module_loading import import_string
from django.utils.text import Truncator
from django.utils.translation import gettext_lazy as _
from generic_notifications.channels import BaseChannel
from generic_notifications.models import Notification
from generic_notifications.registry import registry
from mvp.config import MVP_CONFIG
from push_notifications.exceptions import WebPushError
from push_notifications.models import WebPushDevice

from .actions import ReadToken, actions_for

logger = logging.getLogger(__name__)

BODY_LENGTH = 400
ICON_SIZE = 192


def absolute_address(path):
    """Turn a static path or a URL into the absolute address a push carries.

    A path with no scheme and no leading slash is looked up in static files.
    The address is built the way django-generic-notifications builds a
    notification's.

    Args:
        path: A static path, a site-relative address or a URL.

    Returns:
        An absolute URL.
    """
    if not path.startswith(("http://", "https://", "/")):
        path = static(path)
    return Notification(url=path).get_absolute_url()


class PushChannel(BaseChannel):
    """Deliver each notification to the browsers its recipient turned push on in.

    Push is sent as the notification is created. It has no digest, so a person
    who gets a type as a daily digest by email still gets its push at once.
    """

    key = "push"
    name = _("Push")
    supports_realtime = True
    supports_digest = False

    def recipient_language(self, user):
        """Give the language the person's push is written in.

        Django has no language per person, so this is the site's. A project
        that stores one overrides this.

        Args:
            user: The person the push is sent to.

        Returns:
            A language code.
        """
        return settings.LANGUAGE_CODE

    def icon(self, notification_type=None):
        """Give the address of the icon a push shows, or None for no icon.

        The notification type's ``push_icon`` comes first, then the
        ``MVP_COMMUNITY_PUSH_ICON`` setting, then the site's own icon from
        django-mvp's brand. Each is a static path or a URL, and is sent as an
        absolute address, built the way django-generic-notifications builds
        a notification's.

        Args:
            notification_type: The type of the notification being pushed, or
                None for the push that confirms push is on.

        Returns:
            An absolute URL, or None when there is no icon.
        """
        icon = getattr(notification_type, "push_icon", None) or getattr(
            settings, "MVP_COMMUNITY_PUSH_ICON", None
        )
        if not icon:
            try:
                resolver = import_string(MVP_CONFIG["brand"]["icon_resolver"])
                icon = resolver(None, ICON_SIZE, "light")
            except Exception:  # A project's resolver may fail in any way.
                icon = None
        return absolute_address(icon) if icon else None

    def image(self, notification_type, notification):
        """Give the address of the large image a push shows, or None.

        A type gives one per notification from ``get_push_image(notification)``,
        such as the picture from the post someone replied to. Each is a static
        path or a URL, sent as an absolute address. Systems that draw no image
        (macOS, iPhone, Firefox) show the push without it.

        Args:
            notification_type: The type of the notification being pushed, or None.
            notification: The notification being pushed.

        Returns:
            An absolute URL, or None when the type gives no image.
        """
        getter = getattr(notification_type, "get_push_image", None)
        if getter is None:
            return None
        image = getter(notification_type(), notification)
        return absolute_address(image) if image else None

    def actions(self, notification_type, notification):
        """Give the payloads of the buttons a push carries.

        A button that fails to build, because its type's code raised or its
        address is not a path of the site, is logged and left off, so the
        push is still sent.

        Args:
            notification_type: The type of the notification being pushed, or None.
            notification: The notification being pushed.

        Returns:
            A list of button payloads, at most two.
        """
        try:
            buttons = actions_for(notification_type, notification)
        except Exception:  # A type's own code may fail in any way.
            logger.warning("Push buttons failed for %s", notification.pk, exc_info=True)
            return []
        payloads = []
        for button in buttons:
            try:
                payloads.append(button.payload(notification))
            except Exception:  # A callable address may fail in any way.
                logger.warning(
                    "Push button %r failed for %s",
                    button.key,
                    notification.pk,
                    exc_info=True,
                )
        return payloads

    def message(self, notification):
        """Build what the service worker shows for one notification, as a dict.

        Args:
            notification: The notification being pushed.

        Returns:
            A dict with the ``title``, the ``body``, the ``url`` the
            notification opens, the ``tag`` that keeps one push per
            notification, the ``read_url`` its Mark as read button posts to
            and, when there are any, the ``icon``, the ``image`` and the
            ``actions``.
        """
        try:
            notification_type = registry.get_type(notification.notification_type)
        except KeyError:
            notification_type = None
        with translation.override(self.recipient_language(notification.recipient)):
            message = {
                "title": str(notification.get_subject()),
                "body": Truncator(str(notification.get_text())).chars(BODY_LENGTH),
                "url": reverse(
                    "mvp_community_notifications:open", args=[notification.pk]
                ),
                "tag": f"notification-{notification.pk}",
                "read_url": reverse(
                    "mvp_community_push:read", args=[ReadToken.sign(notification)]
                ),
            }
            actions = self.actions(notification_type, notification)
        icon = self.icon(notification_type)
        if icon:
            message["icon"] = icon
        try:
            image = self.image(notification_type, notification)
        except Exception:  # A type's own code may fail in any way.
            logger.warning("Push image failed for %s", notification.pk, exc_info=True)
            image = None
        if image:
            message["image"] = image
        if actions:
            message["actions"] = actions
        return message

    def payload(self, notification):
        """Build what the service worker shows for one notification.

        Args:
            notification: The notification being pushed.

        Returns:
            The ``message`` as a JSON string.
        """
        return json.dumps(self.message(notification))

    def deliver(self, subscription, payload):
        """Send one payload to one subscription, never raising.

        A subscription the push service refuses, or cannot be reached, is
        logged and skipped, so one browser never stops the others.

        Args:
            subscription: The ``WebPushDevice`` to send to.
            payload: The JSON string to send.
        """
        try:
            subscription.send_message(payload)
        except (WebPushError, requests.RequestException):
            logger.warning(
                "Push to subscription %s failed.", subscription.pk, exc_info=True
            )

    def send_test(self, subscription):
        """Send the push that tells a person it is on for their browser.

        Args:
            subscription: The ``WebPushDevice`` that was just turned on.
        """
        with translation.override(self.recipient_language(subscription.user)):
            message = {
                "title": str(_("Push notifications")),
                "body": str(_("Push is on for this browser.")),
                "url": reverse("mvp_community_notifications:preferences"),
            }
        icon = self.icon()
        if icon:
            message["icon"] = icon
        self.deliver(subscription, json.dumps(message))

    def send_now(self, notification):
        """Send one notification to each active subscription of its recipient.

        A subscription the push service refuses, or cannot be reached, is
        logged and skipped, so one browser never stops the others.

        Args:
            notification: The notification to send.
        """
        payload = self.payload(notification)
        subscriptions = WebPushDevice.objects.filter(
            user=notification.recipient, active=True
        )
        for subscription in subscriptions:
            self.deliver(subscription, payload)
