"""The views that turn push on for a browser."""

import base64
import binascii
import json

from django.contrib import messages
from django.contrib.auth.decorators import login_not_required
from django.contrib.auth.mixins import LoginRequiredMixin
from django.http import HttpResponse, HttpResponseBadRequest
from django.shortcuts import get_object_or_404, redirect
from django.urls import reverse
from django.utils.decorators import method_decorator
from django.utils.translation import gettext as _
from django.views import View
from django.views.decorators.cache import cache_control
from django.views.decorators.csrf import csrf_exempt
from django.views.generic import TemplateView
from generic_notifications.models import Notification
from generic_notifications.registry import registry
from push_notifications.models import WebPushDevice

from .actions import read_token_payload
from .subscriptions import SESSION_KEY, Browser, is_push_endpoint

NAME_LENGTH = 255
SUBSCRIPTION_LIMIT = 20
P256DH_BYTES = 65
AUTH_BYTES = 16


@method_decorator(
    [login_not_required, cache_control(no_cache=True)],
    name="dispatch",
)
class WorkerView(TemplateView):
    """Serve the service worker that shows a push and opens it on a click.

    A browser fetches it signed out too, and checks it for a change on every
    visit, so it is never kept without revalidating.
    """

    template_name = "mvp_community/push/worker.js"
    content_type = "text/javascript"


class SubscribeView(LoginRequiredMixin, View):
    """Store the push subscription a browser made and send it a test push."""

    http_method_names = ["post", "options"]
    raise_exception = True

    @staticmethod
    def decoded_length(value):
        """Count the bytes a URL-safe base64 string decodes to.

        Args:
            value: The string a browser sent.

        Returns:
            The number of bytes, or None when the string is not URL-safe base64.
        """
        try:
            return len(base64.urlsafe_b64decode(value + "=" * (-len(value) % 4)))
        except (binascii.Error, ValueError):
            return None

    def read(self, request):
        """Read and check the subscription a browser posted.

        Args:
            request: The POST request carrying the browser's JSON.

        Returns:
            A tuple of the endpoint, the ``p256dh`` key, the ``auth`` secret and
            the ``previous`` endpoint the browser dropped (an empty string when
            there is none), or None when anything is missing, malformed or not
            accepted.
        """
        try:
            data = json.loads(request.body)
        except ValueError:
            return None
        if not isinstance(data, dict) or not isinstance(data.get("keys"), dict):
            return None
        endpoint = data.get("endpoint")
        p256dh = data["keys"].get("p256dh")
        auth = data["keys"].get("auth")
        if not all(
            isinstance(value, str) and value for value in (endpoint, p256dh, auth)
        ):
            return None
        if self.decoded_length(p256dh) != P256DH_BYTES:
            return None
        if self.decoded_length(auth) != AUTH_BYTES:
            return None
        if not is_push_endpoint(endpoint):
            return None
        previous = data.get("previous") or ""
        if not isinstance(previous, str):
            return None
        return endpoint, p256dh, auth, previous

    @staticmethod
    def keep_within_limit(user):
        """Delete the person's oldest subscriptions beyond ``SUBSCRIPTION_LIMIT``.

        Every notification is sent to each of a person's subscriptions, so the
        number is capped.

        Args:
            user: The person who just stored a subscription.
        """
        beyond = WebPushDevice.objects.filter(user=user).order_by(
            "-date_created", "-pk"
        )[SUBSCRIPTION_LIMIT:]
        WebPushDevice.objects.filter(
            pk__in=list(beyond.values_list("pk", flat=True))
        ).delete()

    def post(self, request):
        """Store the subscription, remember it for the card and send a test.

        One row is kept for each person and endpoint, so turning push on again
        in the same browser updates it. When the browser dropped a subscription
        made with an earlier key, the person's row for it is deleted.

        Args:
            request: The POST request carrying the browser's JSON.

        Returns:
            A 204, or a 400 with nothing stored when the JSON is not accepted.
        """
        fields = self.read(request)
        if fields is None:
            return HttpResponseBadRequest()
        endpoint, p256dh, auth, previous = fields
        if previous and previous != endpoint:
            WebPushDevice.objects.filter(
                user=request.user, registration_id=previous
            ).delete()
        subscription = WebPushDevice.objects.update_or_create(
            user=request.user,
            registration_id=endpoint,
            defaults={
                "p256dh": p256dh,
                "auth": auth,
                "active": True,
                "name": request.headers.get("User-Agent", "")[:NAME_LENGTH],
            },
        )[0]
        self.keep_within_limit(request.user)
        request.session[SESSION_KEY] = True
        registry.get_channel("push")().send_test(subscription)
        return HttpResponse(status=204)


class StopView(LoginRequiredMixin, View):
    """Stop push to one of the signed-in person's browsers."""

    http_method_names = ["post", "options"]
    raise_exception = True

    def post(self, request, pk):
        """Delete the subscription and go back to the preferences page.

        Another person's subscription is a 404 and changes nothing. The
        browser's own push subscription is left alone, because a browser shared
        by two people has one endpoint for both.

        Args:
            request: The POST request from the row's Stop button.
            pk: The id of the subscription to stop.

        Returns:
            A redirect to the notification preferences page.
        """
        subscription = get_object_or_404(WebPushDevice, pk=pk, user=request.user)
        label = Browser.from_user_agent(subscription.name).label
        subscription.delete()
        messages.success(
            request, _("Push to %(browser)s is stopped.") % {"browser": label}
        )
        return redirect(reverse("mvp_community_notifications:preferences"))


@method_decorator([csrf_exempt, login_not_required], name="dispatch")
class MarkReadView(View):
    """Mark one notification read from the Mark as read button on its push.

    The service worker posts here without opening the site. The browser may
    not be signed in, so the signed token in the address stands in for the
    session: it names the notification and its recipient, and only marks
    that one read. A forged, old or mismatched token changes nothing.
    """

    http_method_names = ["post", "options"]

    def post(self, request, token):
        """Mark it read and answer with no content.

        Args:
            request: The POST request from the service worker.
            token: The signed token from the address.

        Returns:
            204 when the notification is now read, 404 when the token is not
            valid or the notification is gone.
        """
        data = read_token_payload(token)
        if data is None:
            return HttpResponse(status=404)
        pk, recipient = data
        notification = Notification.objects.filter(
            pk=pk, recipient_id=recipient
        ).first()
        if notification is None:
            return HttpResponse(status=404)
        if notification.read is None:
            notification.mark_as_read()
        return HttpResponse(status=204)
