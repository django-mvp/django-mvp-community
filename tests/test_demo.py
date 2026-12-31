"""The demo project's pages, asserted as rendered."""

# Everything in the demo fails quietly: an unresolvable component renders empty
# and a menu entry whose URL will not resolve is dropped from the tree.

from datetime import datetime, timedelta

import pytest
from django.conf import settings
from django.contrib.auth import get_user_model
from django.contrib.sites.models import Site
from django.core import mail
from django.core.management import CommandError, call_command
from django.db import transaction
from django.shortcuts import resolve_url
from django.test import override_settings
from django.urls import reverse
from django.utils import timezone, translation
from easy_icons import icon
from generic_notifications.models import NotificationFrequencyPreference
from generic_notifications.registry import registry
from post_office import mail as post_office_mail
from post_office.models import STATUS, Email, EmailTemplate
from push_notifications.models import WebPushDevice

import demo.settings as demo_settings
from demo.models import Comment, Post
from mvp_community.contrib.badges.models import Award, Badge, Progress
from mvp_community.integrations.push.subscriptions import (
    Browser,
    is_push_endpoint,
)
from tests.factories import CommentFactory, PostFactory, PushSubscriptionFactory

# The address a page guarded by LoginRequiredMixin sends an anonymous visitor to.
SIGN_IN_URL = resolve_url(settings.LOGIN_URL)


class TestSignIn:
    def test_the_sign_in_page_renders(self, client, db) -> None:
        assert client.get(SIGN_IN_URL).status_code == 200

    def test_a_seeded_account_can_sign_in(self, client, django_user_model) -> None:
        django_user_model.objects.create_user(
            username="regular.user@example.com", password="password"
        )
        response = client.post(
            SIGN_IN_URL,
            {"username": "regular.user@example.com", "password": "password"},
        )
        assert response.status_code == 302
        assert "_auth_user_id" in client.session


class TestOverviewPage:
    def test_it_responds(self, client, db) -> None:
        assert client.get(reverse("overview")).status_code == 200

    def test_the_shell_wraps_it(self, overview_page: str) -> None:
        # A template that fails to extend the shell still returns 200.
        assert 'aria-label="Main navigation"' in overview_page

    def test_the_sidebar_links_the_pages_that_exist(self, overview_page: str) -> None:
        sidebar = overview_page.split('aria-label="Main navigation"', 1)[1]
        sidebar = sidebar.split("</ul>", 1)[0]
        assert f'href="{reverse("overview")}"' in sidebar


@pytest.mark.django_db
class TestOverviewPageInABrowser:
    # Only what a real browser can measure belongs here. A check that works on
    # rendered HTML goes in the class above, which cannot skip.

    def test_the_page_loads_without_a_console_error(
        self, chromium, live_server, page
    ) -> None:
        # A script that throws leaves the markup intact and the page broken.
        errors: list[str] = []
        page.on("pageerror", lambda exception: errors.append(str(exception)))

        page.goto(live_server.url + reverse("overview"))

        assert errors == []


class TestDemoNotificationTypes:
    # The demo registers its types from DemoConfig.ready(), so a page that lists
    # them has something to list.

    @pytest.mark.parametrize(
        "key", ["reply_received", "new_follower", "course_updated", "security_notice"]
    )
    def test_the_demo_registers_its_notification_types(self, key: str) -> None:
        from generic_notifications.registry import registry

        assert registry.get_type(key).key == key

    def test_a_security_notice_is_always_sent_by_email(self) -> None:
        from generic_notifications.registry import registry

        required = registry.get_type("security_notice").required_channels
        assert [channel.key for channel in required] == ["email"]


class TestBellInTheShell:
    BELL = 'id="mvp-community-bell"'

    def test_the_count_is_shown_to_a_person_with_unread_notifications(
        self, client, signed_in, make_notifications
    ) -> None:
        make_notifications(3)

        page = client.get(reverse("overview")).content.decode()

        assert '<span aria-hidden="true">3</span>' in page

    def test_no_count_is_shown_when_nothing_is_unread(self, client, signed_in) -> None:
        page = client.get(reverse("overview")).content.decode()

        assert self.BELL in page
        assert 'class="badge' not in page.split(self.BELL, 1)[1].split("</div>", 1)[0]

    def test_the_bell_links_to_the_notifications_page(self, client, signed_in) -> None:
        page = client.get(reverse("overview")).content.decode()

        bell = page.split(self.BELL, 1)[1].split("</div>", 1)[0]
        assert f'href="{reverse("mvp_community_notifications:list")}"' in bell

    def test_the_bell_refreshes_itself_from_its_route_and_on_the_changed_event(
        self, client, signed_in
    ) -> None:
        page = client.get(reverse("overview")).content.decode()

        bell = page.split(self.BELL, 1)[1].split(">", 1)[0]
        assert f'hx-get="{reverse("mvp_community_notifications:bell")}"' in bell
        assert "notifications:changed" in bell
        assert "every 60s" in bell

    def test_a_signed_out_visitor_sees_no_bell(self, client, db) -> None:
        assert self.BELL not in client.get(reverse("overview")).content.decode()


class TestSendNotificationView:
    URL = "/send-notification/"

    def test_it_sends_the_signed_in_person_a_notification_and_asks_the_bell_to_refresh(
        self, client, signed_in
    ) -> None:
        response = client.post(self.URL)

        assert response.status_code == 204
        assert response["HX-Trigger"] == "notifications:changed"
        assert signed_in.notifications.count() == 1

    def test_signed_out_is_sent_to_sign_in(self, client, db) -> None:
        response = client.post(self.URL)

        assert response.status_code == 302
        assert response["Location"].startswith(SIGN_IN_URL)


class TestMail:
    # The settings are the demo's own, so deleting a line of the documented
    # configuration fails these. Only the backend the queue hands email to is
    # replaced: django-anymail's test backend, which keeps the suite on the
    # path a provider takes.

    @pytest.fixture
    def configure(self, db):
        def apply(priority: str):
            return override_settings(
                EMAIL_BACKEND=demo_settings.EMAIL_BACKEND,
                POST_OFFICE={
                    **demo_settings.POST_OFFICE,
                    "BACKENDS": {"default": "anymail.backends.test.EmailBackend"},
                    "DEFAULT_PRIORITY": priority,
                },
            )

        return apply

    def send(self) -> None:
        mail.send_mail("Hello", "Body", "from@example.com", ["to@example.com"])

    def test_an_email_is_queued_and_not_handed_to_the_backend(self, configure) -> None:
        with configure("medium"):
            self.send()

        email = Email.objects.get()
        assert email.status == STATUS.queued
        assert mail.outbox == []

    def test_sending_the_queue_hands_it_over_and_logs_it_as_sent(
        self, configure
    ) -> None:
        with configure("medium"):
            self.send()
            call_command("send_queued_mail")

        email = Email.objects.get()
        assert email.status == STATUS.sent
        assert email.logs.get().status == STATUS.sent
        assert [message.to for message in mail.outbox] == [["to@example.com"]]

    def test_with_a_priority_of_now_it_is_handed_over_during_the_call(
        self, configure
    ) -> None:
        with configure("now"):
            self.send()

        assert [message.to for message in mail.outbox] == [["to@example.com"]]
        email = Email.objects.get()
        assert email.status == STATUS.sent
        assert email.logs.count() == 1


class TestStoredTemplate:
    # A template staff write in the admin, extending the layout django-mvp
    # ships. The German translation writes its own footer because the layout's
    # default one is English.
    SENT_BY = "Sent by"

    @pytest.fixture
    def welcome(self, db) -> EmailTemplate:
        layout = '{% extends "mvp/email/base.html" %}'
        english = EmailTemplate.objects.create(
            name="welcome",
            subject="Welcome",
            html_content=layout
            + "{% block body %}<h1>Hello there</h1><p>English body.</p>{% endblock %}",
        )
        EmailTemplate.objects.create(
            name="welcome",
            language="de",
            default_template=english,
            subject="Willkommen",
            html_content=layout
            + "{% block body %}<h1>Hallo zusammen</h1><p>Deutscher Text.</p>{% endblock %}"
            + "{% block footer %}<p>Deutsche Fusszeile.</p>{% endblock %}",
        )
        return english

    def test_a_translation_is_sent_in_the_layout_with_its_own_footer(
        self, welcome
    ) -> None:
        with translation.override("de"):
            email = post_office_mail.send(
                "to@example.com",
                "from@example.com",
                template="welcome",
                language="de",
                priority="medium",
            )

        assert email.subject == "Willkommen"
        html = email.html_message
        assert "Deutscher Text." in html
        assert "English body." not in html
        assert "Deutsche Fusszeile." in html
        assert self.SENT_BY not in html
        assert '<html lang="de"' in html
        # Inlined: the rule from the layout's style element is on the element.
        assert "<h1 style=" in html

    def test_a_language_with_no_translation_raises_and_writes_no_row(
        self, welcome
    ) -> None:
        with pytest.raises(EmailTemplate.DoesNotExist):
            post_office_mail.send(
                "to@example.com",
                "from@example.com",
                template="welcome",
                language="fr",
                priority="medium",
            )

        assert not Email.objects.exists()

    def test_an_edit_to_a_translation_reaches_the_next_email(self, welcome) -> None:
        # django-post-office clears a different cache entry from the one it
        # reads when a translation is saved, so with its template cache on
        # this edit would be ignored. The demo turns the cache off.
        def send_in_german() -> Email:
            with translation.override("de"):
                return post_office_mail.send(
                    "to@example.com",
                    "from@example.com",
                    template="welcome",
                    language="de",
                    priority="medium",
                )

        send_in_german()
        german = EmailTemplate.objects.get(name="welcome", language="de")
        german.subject = "Herzlich willkommen"
        german.save()

        assert send_in_german().subject == "Herzlich willkommen"


@pytest.mark.django_db
class TestSeedDemo:
    @pytest.fixture(autouse=True)
    def debug_on(self, settings):
        settings.DEBUG = True

    def test_the_site_domain_is_the_one_in_the_environment(self, monkeypatch) -> None:
        monkeypatch.setenv("DEMO_SITE_DOMAIN", "devserver:8123")

        call_command("seed_demo", verbosity=0)

        assert Site.objects.get_current().domain == "devserver:8123"

    def test_the_site_domain_defaults_to_the_local_server(self, monkeypatch) -> None:
        monkeypatch.delenv("DEMO_SITE_DOMAIN", raising=False)
        Site.objects.filter(pk=settings.SITE_ID).update(domain="example.com")

        call_command("seed_demo", verbosity=0)

        assert Site.objects.get_current().domain == "localhost:8000"


@pytest.mark.django_db
class TestSeedNotificationEmail:
    @pytest.fixture(autouse=True)
    def seeded(self, settings, django_user_model):
        settings.DEBUG = True
        # pytest-django swaps the mail backend for an in-memory one, which skips the queue.
        settings.EMAIL_BACKEND = "post_office.EmailBackend"
        settings.POST_OFFICE = {**settings.POST_OFFICE, "DEFAULT_PRIORITY": "medium"}
        django_user_model.objects.create_user(
            username="regular.user@example.com",
            email="regular.user@example.com",
            password="password",
        )

    def test_it_queues_a_notice_a_notification_and_both_digests_to_the_regular_user(
        self,
    ) -> None:
        call_command("seed_notification_email", verbosity=0)

        emails = Email.objects.all()
        assert emails.count() == 4
        assert {tuple(email.to) for email in emails} == {("regular.user@example.com",)}

    def test_running_it_again_sends_the_same_four(self) -> None:
        call_command("seed_notification_email", verbosity=0)
        Email.objects.all().delete()

        call_command("seed_notification_email", verbosity=0)

        assert Email.objects.count() == 4


@pytest.mark.django_db
class TestSeedPush:
    @pytest.fixture(autouse=True)
    def regular_user(self, settings, django_user_model):
        settings.DEBUG = True
        return django_user_model.objects.create_user(
            username="regular.user@example.com",
            email="regular.user@example.com",
            password="password",
        )

    def test_it_refuses_without_debug(self, settings) -> None:
        settings.DEBUG = False

        with pytest.raises(CommandError):
            call_command("seed_push", verbosity=0)

        assert not WebPushDevice.objects.exists()

    def test_it_gives_the_regular_user_an_iphone_and_a_windows_computer(
        self, regular_user
    ) -> None:
        call_command("seed_push", verbosity=0)

        browsers = {
            Browser.from_user_agent(row.name).label
            for row in WebPushDevice.objects.filter(user=regular_user)
        }
        assert browsers == {"Safari on iPhone", "Chrome on Windows"}

    def test_the_endpoints_are_on_allowed_push_services(self) -> None:
        call_command("seed_push", verbosity=0)

        assert all(
            is_push_endpoint(row.registration_id) for row in WebPushDevice.objects.all()
        )

    def test_running_it_again_leaves_two_subscriptions(self, regular_user) -> None:
        call_command("seed_push", verbosity=0)
        call_command("seed_push", verbosity=0)

        assert WebPushDevice.objects.filter(user=regular_user).count() == 2

    def test_the_preferences_page_lists_both(self, client, regular_user) -> None:
        call_command("seed_push", verbosity=0)
        client.force_login(regular_user)

        push = client.get(reverse("mvp_community_notifications:preferences")).context[
            "push"
        ]

        assert len(push["subscriptions"]) == 2


class TestPushPreviewPage:
    def test_it_is_for_signed_in_people(self, client, db) -> None:
        response = client.get(reverse("push_preview"))

        assert response.status_code == 302
        assert response["Location"].startswith(SIGN_IN_URL)

    def test_it_previews_every_type_with_the_payload_the_channel_sends(
        self, client, person
    ) -> None:
        client.force_login(person)

        previews = client.get(reverse("push_preview")).context["previews"]

        assert [preview["type"].key for preview in previews] == [
            registered.key for registered in registry.get_all_types()
        ]

    def test_a_type_with_no_notification_yet_shows_a_sample(
        self, client, person
    ) -> None:
        client.force_login(person)

        previews = client.get(reverse("push_preview")).context["previews"]

        assert all(preview["sample"] for preview in previews)

    def test_a_type_the_person_has_shows_their_latest(
        self, client, person, notification
    ) -> None:
        client.force_login(person)

        previews = client.get(reverse("push_preview")).context["previews"]
        reply = next(
            preview for preview in previews if preview["type"].key == "reply_received"
        )

        assert not reply["sample"]
        assert reply["message"]["title"] == notification.get_subject()
        assert reply["message"]["read_url"]

    def test_images_are_drawn_from_wherever_the_page_is_opened(
        self, client, person
    ) -> None:
        client.force_login(person)
        previews = client.get(reverse("push_preview")).context["previews"]
        reply = next(
            preview for preview in previews if preview["type"].key == "reply_received"
        )

        assert reply["message"]["image"].startswith("/")

    def test_it_says_whether_push_is_on(self, client, person) -> None:
        client.force_login(person)
        assert client.get(reverse("push_preview")).context["push_on"] == 0

        PushSubscriptionFactory(user=person)

        assert client.get(reverse("push_preview")).context["push_on"] == 1


class TestSendPush:
    def test_it_sends_the_signed_in_person_a_notification_of_the_type(
        self, client, person
    ) -> None:
        client.force_login(person)

        response = client.post(reverse("send_push", args=["reply_received"]))

        assert response.status_code == 302
        assert person.notifications.get().notification_type == "reply_received"

    def test_a_type_that_does_not_exist_sends_nothing(self, client, person) -> None:
        client.force_login(person)

        response = client.post(reverse("send_push", args=["no_such_type"]))

        assert response["Location"] == reverse("push_preview")
        assert not person.notifications.exists()

    def test_a_get_sends_nothing(self, client, person) -> None:
        client.force_login(person)

        response = client.get(reverse("send_push", args=["reply_received"]))

        assert response.status_code == 405
        assert not person.notifications.exists()


@pytest.mark.django_db
class TestSeedPushPreviews:
    @pytest.fixture(autouse=True)
    def debug_on(self, settings):
        settings.DEBUG = True

    def test_it_refuses_without_debug(self, settings) -> None:
        settings.DEBUG = False

        with pytest.raises(CommandError):
            call_command("seed_push_previews", verbosity=0)

    def test_the_regular_user_has_history_and_the_second_has_none(self) -> None:
        call_command("seed_push_previews", verbosity=0)

        users = get_user_model().objects
        assert users.get(email="regular.user@example.com").notifications.exists()
        assert not users.get(email="regular.user2@example.com").notifications.exists()

    def test_the_reminders_have_a_digest_stored_that_they_never_wait_for(self) -> None:
        call_command("seed_push_previews", verbosity=0)

        stored = NotificationFrequencyPreference.objects.get(
            user__email="regular.user@example.com",
            notification_type="appointment_reminder",
        )
        assert stored.frequency == "daily"


# The icon names the badges components draw, which a project's EASY_ICONS must
# hold or drawing one raises.
BADGES_APP_ICONS = [
    "badges",
    "badges.secret",
    "badges.featured",
    "badges.unfeature",
    "badges.hidden",
    "badges.show",
    "badges.earned",
]


@pytest.mark.django_db
class TestDemoPostsAndComments:
    def test_a_post_and_a_comment_are_saved_and_valid(self) -> None:
        post = PostFactory()
        comment = CommentFactory(post=post)

        post.full_clean()
        comment.full_clean()
        assert comment.post == post


class TestDemoBadgeDefinitions:
    def test_each_badge_has_its_own_slug(self) -> None:
        from mvp_community.contrib import badges

        slugs = [definition.slug for definition in badges.registry.all()]

        assert slugs
        assert len(slugs) == len(set(slugs))

    def test_every_icon_a_badge_or_the_app_draws_is_registered(self) -> None:
        from mvp_community.contrib import badges

        names = {d.icon for d in badges.registry.all()} | set(BADGES_APP_ICONS)
        failures = []
        for name in sorted(names):
            try:
                icon(name)
            except Exception as error:
                failures.append(f"{name}: {error}")

        assert failures == []


@pytest.mark.django_db
class TestDemoBadgeMeasures:
    @pytest.fixture
    def definitions(self):
        from mvp_community.contrib import badges

        return {d.slug: d for d in badges.registry.all()}

    def test_the_writer_counts_the_persons_posts(self, definitions, person) -> None:
        PostFactory.create_batch(2, author=person)
        PostFactory()

        assert definitions["writer"].measure(person) == 2

    def test_the_commenter_counts_comments_on_other_peoples_posts(
        self, definitions, person
    ) -> None:
        CommentFactory.create_batch(2, author=person)
        CommentFactory(author=person, post=PostFactory(author=person))

        assert definitions["commenter"].measure(person) == 2

    def test_the_night_owl_counts_posts_written_in_the_small_hours(
        self, definitions, person
    ) -> None:
        night = timezone.make_aware(datetime(2026, 1, 5, 2, 0))
        day = timezone.make_aware(datetime(2026, 1, 5, 14, 0))
        PostFactory(author=person, created=night)
        PostFactory(author=person, created=day)

        assert definitions["night-owl"].measure(person) == 1
        assert definitions["night-owl"].secret

    def test_a_popular_post_has_three_comments(self, definitions, person) -> None:
        popular = PostFactory(author=person)
        CommentFactory.create_batch(3, post=popular)
        CommentFactory.create_batch(2, post=PostFactory(author=person))

        assert list(definitions["popular-post"].objects(person)) == [popular]

    def test_well_connected_counts_what_the_person_follows(
        self, definitions, person, make_follow
    ) -> None:
        make_follow(person, PostFactory().author)
        make_follow(person, PostFactory().author)
        make_follow(PostFactory().author, person)

        assert definitions["well-connected"].measure(person) == 2

    def test_well_discussed_counts_comments_on_the_persons_posts(
        self, definitions, person
    ) -> None:
        mine = PostFactory(author=person)
        CommentFactory.create_batch(2, post=mine)
        CommentFactory(post=PostFactory())

        assert definitions["well-discussed"].measure(person) == 2

    def test_thread_starter_counts_the_other_people_who_commented(
        self, definitions, person
    ) -> None:
        mine = PostFactory(author=person)
        talker = CommentFactory(post=mine).author
        CommentFactory(post=mine, author=talker)
        CommentFactory(post=mine)
        CommentFactory(post=mine, author=person)

        assert definitions["thread-starter"].measure(person) == 2

    def test_the_writer_is_awarded_by_the_real_checker(self, person) -> None:
        from mvp_community.contrib import badges
        from mvp_community.contrib.badges.checker import BadgeChecker

        BadgeChecker().sync()
        PostFactory(author=person)

        result = badges.check(person, ["writer"])

        assert [a.badge.slug for a in result.awarded] == ["writer"]


class TestPostsPage:
    def test_it_lists_the_posts_newest_first(self, client, person) -> None:
        now = timezone.now()
        old = PostFactory(author=person, created=now - timedelta(days=3))
        new = PostFactory(author=person, created=now - timedelta(days=1))
        middle = PostFactory(author=person, created=now - timedelta(days=2))

        response = client.get(reverse("posts"))

        assert response.status_code == 200
        assert list(response.context["posts"]) == [new, middle, old]

    def test_the_sidebar_links_it(self, client, db) -> None:
        page = client.get(reverse("posts")).content.decode()

        sidebar = page.split('aria-label="Main navigation"', 1)[1]
        sidebar = sidebar.split("</ul>", 1)[0]
        assert f'href="{reverse("posts")}"' in sidebar


class TestWritePost:
    def test_a_signed_in_person_writes_a_post_and_earns_the_writer_badge(
        self, client, signed_in, django_capture_on_commit_callbacks
    ) -> None:
        from mvp_community.contrib.badges.checker import BadgeChecker

        BadgeChecker().sync()

        with django_capture_on_commit_callbacks(execute=True):
            response = client.post(reverse("write_post"), {"title": "My first post"})

        assert response.status_code == 302
        assert response.url == reverse("posts")
        assert Post.objects.get().author == signed_in
        assert Award.objects.filter(user=signed_in, badge__slug="writer").exists()

    def test_a_post_without_a_title_is_not_saved(self, client, signed_in) -> None:
        response = client.post(reverse("write_post"), {"title": "  "})

        assert response.status_code == 302
        assert not Post.objects.exists()

    def test_a_person_not_signed_in_is_sent_to_sign_in(self, client, db) -> None:
        response = client.post(reverse("write_post"), {"title": "Hello"})

        assert response.status_code == 302
        assert response.url.startswith(SIGN_IN_URL)
        assert not Post.objects.exists()

    def test_a_get_is_refused(self, client, signed_in) -> None:
        assert client.get(reverse("write_post")).status_code == 405


@pytest.fixture(scope="class")
def seeded_badges(django_db_setup, django_db_blocker):
    # One seed for every test of a class that only reads what it made, rolled
    # back when the class ends.
    with (
        django_db_blocker.unblock(),
        override_settings(DEBUG=True),
        transaction.atomic(),
    ):
        call_command("seed_badges", verbosity=0)
        yield
        transaction.set_rollback(True)


def count_everything() -> dict[str, int]:
    return {
        model.__name__: model.objects.count()
        for model in (get_user_model(), Post, Comment, Badge, Award, Progress)
    }


@pytest.mark.django_db
@pytest.mark.usefixtures("seeded_badges")
class TestSeedBadges:
    @pytest.fixture
    def regular(self, django_user_model):
        return django_user_model.objects.get(email="regular.user@example.com")

    def test_the_writer_badge_is_held_at_all_three_tiers_and_hidden(
        self, regular
    ) -> None:
        writer = Award.objects.filter(user=regular, badge__slug="writer")

        assert sorted(writer.values_list("tier", flat=True)) == [1, 2, 3]
        assert set(writer.values_list("hidden", flat=True)) == {True}

    def test_other_badges_are_held_at_one_or_two_tiers(self, regular) -> None:
        commenter = Award.objects.filter(user=regular, badge__slug="commenter")
        night_owl = Award.objects.filter(user=regular, badge__slug="night-owl")

        assert sorted(commenter.values_list("tier", flat=True)) == [1, 2]
        assert night_owl.count() == 1
        assert night_owl.get().badge.secret

    def test_two_badges_are_featured(self, regular) -> None:
        featured = Award.objects.filter(user=regular, featured=True)

        assert {a.badge.slug for a in featured} == {"founding-member", "commenter"}

    def test_the_popular_post_badge_is_earned_for_three_posts(self, regular) -> None:
        popular = Award.objects.filter(user=regular, badge__slug="popular-post")

        posts = [award.earned_for for award in popular]
        assert len(posts) == 3
        assert {post.comments.count() >= 3 for post in posts} == {True}

    def test_a_badge_made_in_the_admin_is_awarded_by_staff(self, regular) -> None:
        award = Award.objects.get(user=regular, badge__slug="founding-member")

        assert award.badge.origin == Badge.Origin.ADMIN
        assert award.by_hand
        assert award.awarded_by.email == "staff.user@example.com"

    def test_three_badges_are_started_and_not_earned(self, regular) -> None:
        started = Progress.objects.filter(user=regular, value__gt=0).exclude(
            badge__awards__user=regular
        )

        assert started.count() == 3
        assert {p.badge.secret for p in started} == {False}

    def test_the_second_person_holds_and_has_started_nothing(
        self, django_user_model
    ) -> None:
        second = django_user_model.objects.get(email="regular.user2@example.com")

        assert not Award.objects.filter(user=second).exists()
        assert not Progress.objects.filter(user=second).exists()

    def test_staff_can_manage_badges_awards_and_progress_in_the_admin(
        self, django_user_model
    ) -> None:
        staff = django_user_model.objects.get(email="staff.user@example.com")

        assert staff.is_staff
        assert not staff.is_superuser
        for action in ("add", "change", "delete"):
            for model in ("badge", "award", "progress"):
                assert staff.has_perm(f"mvp_community_badges.{action}_{model}")

    def test_running_it_again_leaves_the_same_data(self) -> None:
        before = count_everything()

        with override_settings(DEBUG=True):
            call_command("seed_badges", verbosity=0)

        assert count_everything() == before


@pytest.mark.django_db
class TestSeedBadgesRefusal:
    def test_it_refuses_unless_debug_is_on(self, settings) -> None:
        settings.DEBUG = False

        with pytest.raises(CommandError):
            call_command("seed_badges", verbosity=0)

        assert not Badge.objects.filter(slug="founding-member").exists()


class TestBadgesPage:
    def test_the_sidebar_links_it(self, client, db) -> None:
        page = client.get(reverse("posts")).content.decode()

        sidebar = page.split('aria-label="Main navigation"', 1)[1]
        sidebar = sidebar.split("</ul>", 1)[0]
        assert f'href="{reverse("badges")}"' in sidebar

    def test_anyone_can_open_it_and_it_lists_the_demos_badges(self, client, db) -> None:
        from mvp_community.contrib.badges.checker import BadgeChecker

        BadgeChecker().sync()

        response = client.get(reverse("badges"))

        listed = {badge.slug for badge in response.context["page_obj"]}
        assert response.status_code == 200
        assert {"writer", "commenter"} <= listed
