"""The buttons a push can carry, and the signed link the Mark as read button posts to.

A notification type names its buttons in ``push_actions``:

    from mvp_community.integrations.push.actions import MARK_READ, OPEN

    @register
    class ReplyReceived(NotificationType):
        push_actions = [OPEN, MARK_READ]

Browsers draw at most two, so only the first two are sent. Where a system draws
no buttons (Safari, macOS, iPhone) the push looks as it does without them, and
tapping it opens the notification.
"""

from django.contrib.auth import get_user_model
from django.core import signing
from django.core.exceptions import ValidationError
from django.utils.translation import gettext_lazy as _

MAX_ACTIONS = 2
READ_SALT = "mvp_community.push.read"
# A push can sit on a device for weeks. After this its Mark as read button
# does nothing, and the person marks it read on the site.
READ_MAX_AGE = 60 * 60 * 24 * 30


class PushAction:
    """A button on a push.

    Attributes:
        key: What the service worker is told was pressed: ``open``,
            ``mark_read``, or ``link`` for a button that opens an address.
        title: The button's text.
    """

    def __init__(self, key, title):
        self.key = key
        self.title = title

    def payload(self, notification):
        """Give what the service worker needs to draw and act on this button.

        Args:
            notification: The notification being pushed.

        Returns:
            A dict with the ``action`` key and the ``title``.
        """
        return {"action": self.key, "title": str(self.title)}


class LinkAction(PushAction):
    """A button that opens an address of its own, such as the post replied to.

    The service worker marks the notification read as it opens the address,
    as tapping the push does.
    """

    def __init__(self, title, url):
        """Name the button and where it goes.

        Args:
            title: The button's text.
            url: A path on the site, such as ``/people/``, or a callable that
                takes the notification and returns one. Any other address is
                refused when the push is built, and the button is left off.
        """
        super().__init__("link", title)
        self.url = url

    def payload(self, notification):
        """Add the address the button opens.

        Args:
            notification: The notification being pushed.

        Returns:
            The base payload with a ``url``.
        """
        url = str(self.url(notification) if callable(self.url) else self.url)
        if not url.startswith("/") or url.startswith("//"):
            raise ValueError(
                f"A link button opens a page of the site, given as a path such "
                f"as /people/, not {url!r}."
            )
        message = super().payload(notification)
        message["url"] = url
        return message


OPEN = PushAction("open", _("Open"))
MARK_READ = PushAction("mark_read", _("Mark as read"))


class ReadToken:
    """The signed address the Mark as read button posts to.

    The button is pressed from the service worker, which may run where the
    person is not signed in, so the token stands in for the session: it names
    the notification and its recipient and nothing else.
    """

    @staticmethod
    def sign(notification):
        """Sign a token for one notification.

        The recipient's key is signed as text, so a user model keyed by
        anything JSON cannot hold, such as a UUID, gets a token too.

        Args:
            notification: The notification being pushed.

        Returns:
            A signed token.
        """
        recipient = str(notification.recipient_id)
        return signing.dumps({"n": notification.pk, "u": recipient}, salt=READ_SALT)

    @staticmethod
    def read(token):
        """Read a token.

        Args:
            token: The token from the address.

        Returns:
            A ``(notification pk, recipient pk)`` pair, or None when the token
            is forged or too old, or names a key the user model cannot hold.
        """
        try:
            data = signing.loads(token, salt=READ_SALT, max_age=READ_MAX_AGE)
            recipient = get_user_model()._meta.pk.to_python(data.get("u"))
        except (signing.BadSignature, ValidationError):
            return None
        return data.get("n"), recipient


def actions_for(notification_type, notification):
    """Give the buttons a type's push carries, at most two.

    A type can choose them per notification by overriding
    ``get_push_actions(notification)``; otherwise its ``push_actions`` list is used.

    Args:
        notification_type: The type class, or None.
        notification: The notification being pushed.

    Returns:
        A list of ``PushAction``.
    """
    if notification_type is None:
        return []
    getter = getattr(notification_type, "get_push_actions", None)
    if getter is not None:
        actions = getter(notification_type(), notification)
    else:
        actions = getattr(notification_type, "push_actions", None) or []
    return list(actions)[:MAX_ACTIONS]
