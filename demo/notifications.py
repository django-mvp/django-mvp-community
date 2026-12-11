"""The demo project's notification types, so every state of the pages can be seen.

Each type shows a different push: with a large image and buttons, with buttons
only, with a link button, and with neither, as a push was before images and
buttons existed.
"""

from generic_notifications.frequencies import RealtimeFrequency
from generic_notifications.types import NotificationType, register

from mvp_community.integrations.notifications.channels import NotificationEmailChannel
from mvp_community.integrations.push.actions import MARK_READ, OPEN, LinkAction


@register
class ReplyReceived(NotificationType):
    """Someone replied to something the person wrote.

    Its push shows the post's picture.
    """

    key = "reply_received"
    name = "Replies"
    description = "When someone replies to something you wrote"
    push_actions = [OPEN, MARK_READ]

    def get_push_image(self, notification):
        """Give the picture from the post that was replied to, when it had one."""
        return notification.metadata.get("image")


@register
class NewFollower(NotificationType):
    """Someone started following the person. Its push has a button to their profile."""

    key = "new_follower"
    name = "New followers"
    description = "When someone starts following you"
    push_actions = [
        LinkAction("View profile", lambda notification: notification.url or "/people/"),
        MARK_READ,
    ]


@register
class CourseUpdated(NotificationType):
    """A course the person takes changed. Its push shows the course's cover."""

    key = "course_updated"
    name = "Course updates"
    description = "When a course you are taking gets new material"
    push_actions = [LinkAction("Open course", "/"), MARK_READ]

    def get_push_image(self, notification):
        """Give the course's cover."""
        return notification.metadata.get("image", "demo/push/pottery.jpg")


@register
class AppointmentReminder(NotificationType):
    """An appointment is about to start.

    Useless in tomorrow's digest, so its email is never put in one.
    """

    key = "appointment_reminder"
    name = "Appointment reminders"
    description = "An hour before an appointment you booked"
    realtime_only = True
    default_frequency = RealtimeFrequency
    push_actions = [MARK_READ]


@register
class SecurityNotice(NotificationType):
    """Something changed about the person's account.

    Always sent by email, with no buttons on its push.
    """

    key = "security_notice"
    name = "Security notices"
    description = "Sign-ins from a new device and changes to your account"
    required_channels = [NotificationEmailChannel]
    default_frequency = RealtimeFrequency
