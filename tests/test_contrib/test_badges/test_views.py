"""The Badges page in the Account Center."""

import copy
import re
from datetime import timedelta
from pathlib import Path

import pytest
from bs4 import BeautifulSoup
from django.contrib import messages
from django.contrib.messages import get_messages
from django.db import connection
from django.shortcuts import resolve_url
from django.test.utils import CaptureQueriesContext
from django.urls import NoReverseMatch, Resolver404, resolve, reverse
from django.utils import timezone

from demo.models import Post
from mvp_community.contrib.badges.definitions import Tier
from mvp_community.contrib.badges.models import Award, Progress
from tests.factories import PostFactory, UserFactory

PAGE_URL = reverse("mvp_community_badges:mine")
ACCOUNT_CENTER_URL = reverse("account-center")
OVERRIDES = Path(__file__).resolve().parents[2] / "templates" / "overrides"
LADDER = [Tier(1, "Bronze"), Tier(5, "Silver"), Tier(10, "Gold")]


def award(person, badge, tier=1, days_ago=0, obj=None, **fields):
    """Give a person one tier of a badge, earned some days ago."""
    given = Award.objects.grant(person, badge, tier=tier, obj=obj)
    fields["awarded_at"] = timezone.now() - timedelta(days=days_ago)
    Award.objects.filter(pk=given.pk).update(**fields)
    return given


def choice_url(slug, choice):
    return reverse("mvp_community_badges:choice", args=[slug, choice])


def levels(response):
    return [message.level for message in get_messages(response.wsgi_request)]


def flags(person, badge):
    """Return (featured, hidden) of each of the person's awards of the badge."""
    return list(
        Award.objects.filter(user=person, badge=badge)
        .order_by("tier")
        .values_list("featured", "hidden")
    )


def links_in(markup: str) -> list[str]:
    return re.findall(r'<a[^>]*href="([^"]*)"', markup)


class TestAccountBadgesView:
    def test_a_person_not_signed_in_is_sent_to_sign_in(
        self, client, db, settings
    ) -> None:
        response = client.get(PAGE_URL)

        assert response.status_code == 302
        assert response.url == f"{resolve_url(settings.LOGIN_URL)}?next={PAGE_URL}"

    def test_each_enabled_badge_held_is_listed_once_newest_first(
        self, client, signed_in, define_badge
    ) -> None:
        ladder = define_badge("ladder", tiers=LADDER)
        solo = define_badge("solo")
        off = define_badge("off")
        award(signed_in, ladder, tier=1, days_ago=5)
        award(signed_in, ladder, tier=2, days_ago=3)
        award(signed_in, solo, days_ago=1)
        award(signed_in, off, days_ago=0)
        off.enabled = False
        off.save()

        response = client.get(PAGE_URL)

        earned = response.context["mine"].earned
        assert [entry.badge.slug for entry in earned] == ["solo", "ladder"]
        assert earned[1].tier.number == 2
        page = response.content.decode()
        assert 'id="badge-ladder"' in page
        assert 'id="badge-solo"' in page
        assert "badge-off" not in page

    def test_the_next_tier_is_shown_until_the_top_and_never_for_a_per_object_badge(
        self, client, signed_in, define_badge
    ) -> None:
        ladder = define_badge("ladder", tiers=LADDER)
        each = define_badge("each", per_object=True)
        Progress.objects.create(user=signed_in, badge=ladder, value=7)
        award(signed_in, ladder, tier=2)
        award(signed_in, each, obj=PostFactory(author=signed_in))

        earned = {
            entry.badge.slug: entry
            for entry in client.get(PAGE_URL).context["mine"].earned
        }

        assert (earned["ladder"].value, earned["ladder"].next_tier.number) == (7, 3)
        assert earned["each"].next_tier is None

        award(signed_in, ladder, tier=3)
        earned = client.get(PAGE_URL).context["mine"].earned
        assert next(e for e in earned if e.badge.slug == "ladder").next_tier is None

    def test_a_first_tier_given_by_hand_with_no_progress_reads_zero(
        self, client, signed_in, define_badge
    ) -> None:
        ladder = define_badge("ladder", tiers=[Tier(1), Tier(10)])
        award(signed_in, ladder, tier=1)

        page = BeautifulSoup(client.get(PAGE_URL).content, "html.parser")

        bar = page.select_one("#badge-ladder progress")
        assert bar["value"] == "0"
        assert "None" not in bar.get("aria-label", "")
        assert "None" not in page.select_one("#badge-ladder").get_text()

    def test_a_badge_awarded_by_hand_names_who_awarded_it(
        self, client, signed_in, define_badge
    ) -> None:
        solo = define_badge("solo")
        staff = UserFactory(first_name="Ada", last_name="Lovelace")
        Award.objects.grant(signed_in, solo, by=staff)

        response = client.get(PAGE_URL)

        assert response.context["mine"].earned[0].awarded_by == staff
        assert "Ada Lovelace" in response.content.decode()

    def test_a_per_object_badge_shows_its_count_and_its_objects_linked(
        self, client, signed_in, define_badge, monkeypatch
    ) -> None:
        monkeypatch.setattr(
            Post, "get_absolute_url", lambda post: f"/posts/{post.pk}/", raising=False
        )
        each = define_badge("each", per_object=True)
        older = PostFactory(author=signed_in)
        newer = PostFactory(author=signed_in)
        award(signed_in, each, obj=older, days_ago=2)
        award(signed_in, each, obj=newer, days_ago=1)

        response = client.get(PAGE_URL)

        entry = response.context["mine"].earned[0]
        assert entry.times == 2
        assert entry.earned_for == [newer, older]
        links = links_in(response.content.decode())
        assert f"/posts/{newer.pk}/" in links
        assert f"/posts/{older.pk}/" in links
        assert links.index(f"/posts/{newer.pk}/") < links.index(f"/posts/{older.pk}/")

    def test_an_object_without_an_address_is_shown_without_a_link(
        self, client, signed_in, define_badge
    ) -> None:
        each = define_badge("each", per_object=True)
        post = PostFactory(author=signed_in, title="Plain post")
        award(signed_in, each, obj=post)

        page = client.get(PAGE_URL).content.decode()

        assert "Plain post" in page
        assert f"/posts/{post.pk}/" not in links_in(page)

    def test_badges_in_progress_are_listed_closest_first_and_only_those(
        self, client, signed_in, define_badge
    ) -> None:
        far = define_badge("far", tiers=[10])
        near = define_badge("near", tiers=[10])
        secret = define_badge("secretive", tiers=[10], secret=True)
        each = define_badge("each", per_object=True)
        off = define_badge("off", tiers=[10])
        for row, value in ((far, 2), (near, 8), (secret, 9), (each, 9), (off, 9)):
            Progress.objects.create(user=signed_in, badge=row, value=value)
        off.enabled = False
        off.save()

        response = client.get(PAGE_URL)

        started = response.context["mine"].in_progress
        assert [item.badge.slug for item in started] == ["near", "far"]
        page = response.content.decode()
        for slug in ("secretive", "each", "off"):
            assert f"badge-{slug}" not in page

    def test_a_person_with_nothing_sees_the_empty_state_with_no_list(
        self, client, signed_in
    ) -> None:
        response = client.get(PAGE_URL)

        assert response.status_code == 200
        assert response.context["mine"].earned == []
        assert response.context["mine"].in_progress == []
        assert 'id="badge-' not in response.content.decode()

    def test_the_link_to_every_badge_is_drawn_only_when_the_named_route_resolves(
        self, client, signed_in, settings
    ) -> None:
        settings.MVP_COMMUNITY_BADGES = {"list_url": "push_preview"}
        linked = client.get(PAGE_URL).content.decode()

        settings.MVP_COMMUNITY_BADGES = {"list_url": "no-such-route"}
        response = client.get(PAGE_URL)

        assert reverse("push_preview") in links_in(linked)
        assert response.status_code == 200
        assert response.context["list_name"] == "no-such-route"
        assert reverse("push_preview") not in links_in(response.content.decode())

    def test_the_page_runs_the_same_queries_for_three_badges_as_for_thirty(
        self, client, signed_in, define_badge
    ) -> None:
        def hold(count, prefix):
            for index in range(count):
                slug = f"{prefix}-{index}"
                if index % 3 == 0:
                    row = define_badge(slug, tiers=LADDER)
                    for tier in (1, 2):
                        award(signed_in, row, tier=tier, days_ago=index)
                elif index % 3 == 1:
                    row = define_badge(slug, tiers=[10])
                    Progress.objects.create(user=signed_in, badge=row, value=2)
                else:
                    row = define_badge(slug, per_object=True)
                    for post in (
                        PostFactory(author=signed_in),
                        PostFactory(author=signed_in),
                        signed_in,
                    ):
                        award(signed_in, row, obj=post)

        def queries():
            with CaptureQueriesContext(connection) as ran:
                assert client.get(PAGE_URL).status_code == 200
            return len(ran)

        hold(3, "few")
        queries()
        few = queries()
        hold(27, "many")
        assert queries() == few

    def test_the_page_runs_the_same_queries_for_badges_given_by_many_staff(
        self, client, signed_in, define_badge
    ) -> None:
        def hold(count, prefix):
            for index in range(count):
                row = define_badge(f"{prefix}-{index}")
                Award.objects.grant(signed_in, row, by=UserFactory())

        def queries():
            with CaptureQueriesContext(connection) as ran:
                assert client.get(PAGE_URL).status_code == 200
            return len(ran)

        hold(3, "few")
        queries()
        few = queries()
        hold(27, "many")
        assert queries() == few


@pytest.fixture
def override(settings):
    """Put one override directory ahead of the package's templates."""

    def use(name: str) -> None:
        templates = copy.deepcopy(settings.TEMPLATES)
        templates[0]["DIRS"] = [*templates[0]["DIRS"], OVERRIDES / name]
        settings.TEMPLATES = templates

    return use


class TestBadgesPageOverrides:
    def test_the_project_page_replaces_the_packages(
        self, client, signed_in, override
    ) -> None:
        override("badges_account_page")

        page = client.get(PAGE_URL).content.decode()

        assert 'data-override="badges_account_page"' in page

    def test_the_project_award_row_replaces_the_packages(
        self, client, signed_in, define_badge, override
    ) -> None:
        award(signed_in, define_badge("solo"))
        award(signed_in, define_badge("other"))
        override("badges_award_row")

        page = client.get(PAGE_URL).content.decode()

        assert page.count('data-override="badges_award_row"') == 2
        assert 'id="badge-solo"' not in page

    def test_the_project_progress_row_replaces_the_packages(
        self, client, signed_in, define_badge, override
    ) -> None:
        row = define_badge("started", tiers=[10])
        Progress.objects.create(user=signed_in, badge=row, value=2)
        override("badges_progress_row")

        page = client.get(PAGE_URL).content.decode()

        assert 'data-override="badges_progress_row"' in page
        assert 'id="badge-started"' not in page

    def test_the_project_card_replaces_the_packages(
        self, client, signed_in, override
    ) -> None:
        override("badges_account_card")

        page = client.get(ACCOUNT_CENTER_URL).content.decode()

        assert 'data-override="badges_account_card"' in page
        assert PAGE_URL not in links_in(page.split('id="account-center-cards"', 1)[1])


class TestAwardChoiceView:
    def test_featuring_a_held_badge_features_every_award_of_it(
        self, client, signed_in, define_badge
    ) -> None:
        ladder = define_badge("ladder", tiers=LADDER)
        award(signed_in, ladder, tier=1)
        award(signed_in, ladder, tier=2)

        response = client.post(choice_url("ladder", "feature"), {"on": "1"})

        assert response.status_code == 302
        assert response.url == f"{PAGE_URL}#badge-ladder"
        assert flags(signed_in, ladder) == [(True, False), (True, False)]
        assert levels(response) == [messages.SUCCESS]

    def test_a_person_at_the_limit_cannot_feature_another(
        self, client, signed_in, define_badge, settings
    ) -> None:
        settings.MVP_COMMUNITY_BADGES = {"featured_limit": 2}
        first = define_badge("first")
        second = define_badge("second")
        third = define_badge("third")
        award(signed_in, first, featured=True)
        award(signed_in, second, featured=True)
        award(signed_in, third)

        response = client.post(choice_url("third", "feature"), {"on": "1"})

        assert flags(signed_in, third) == [(False, False)]
        assert levels(response) == [messages.WARNING]
        assert response.url == PAGE_URL

    def test_the_limit_is_counted_after_locking_the_person_s_awards_in_a_transaction(
        self, client, signed_in, define_badge, monkeypatch
    ) -> None:
        # SQLite ignores the lock, so the test asks for it: one call, made inside
        # a transaction of its own, which opens a savepoint within the test's.
        solo = define_badge("solo")
        award(signed_in, solo)
        depths = []
        real = Award.objects.select_for_update

        def locked(*args, **kwargs):
            depths.append(len(connection.savepoint_ids))
            return real(*args, **kwargs)

        monkeypatch.setattr(Award.objects, "select_for_update", locked)
        outside = len(connection.savepoint_ids)

        client.post(choice_url("solo", "feature"), {"on": "1"})

        assert depths == [outside + 1]
        assert flags(signed_in, solo) == [(True, False)]

    def test_no_lock_is_taken_to_hide_a_badge_or_for_one_that_is_not_held(
        self, client, signed_in, define_badge, monkeypatch
    ) -> None:
        solo = define_badge("solo")
        define_badge("other")
        award(signed_in, solo)
        calls = []
        monkeypatch.setattr(
            Award.objects, "select_for_update", lambda *a, **k: calls.append(1)
        )

        client.post(choice_url("solo", "hide"), {"on": "1"})
        client.post(choice_url("other", "feature"), {"on": "1"})

        assert calls == []

    def test_the_default_limit_is_three(self, client, signed_in, define_badge) -> None:
        rows = [define_badge(f"badge-{index}") for index in range(4)]
        for row in rows:
            award(signed_in, row)

        for row in rows:
            client.post(choice_url(row.slug, "feature"), {"on": "1"})

        held = Award.objects.filter(user=signed_in, featured=True)
        assert held.count() == 3

    def test_stopping_featuring_takes_a_badge_off_the_profile(
        self, client, signed_in, define_badge
    ) -> None:
        solo = define_badge("solo")
        award(signed_in, solo, featured=True)

        response = client.post(choice_url("solo", "feature"), {"on": "0"})

        assert flags(signed_in, solo) == [(False, False)]
        assert levels(response) == [messages.SUCCESS]

    def test_anything_but_one_turns_the_choice_off(
        self, client, signed_in, define_badge
    ) -> None:
        solo = define_badge("solo")
        award(signed_in, solo, featured=True)

        client.post(choice_url("solo", "feature"))

        assert flags(signed_in, solo) == [(False, False)]

    def test_hiding_a_badge_also_stops_featuring_it(
        self, client, signed_in, define_badge
    ) -> None:
        solo = define_badge("solo")
        award(signed_in, solo, featured=True)

        response = client.post(choice_url("solo", "hide"), {"on": "1"})

        assert flags(signed_in, solo) == [(False, True)]
        assert levels(response) == [messages.SUCCESS]

    def test_featuring_a_hidden_badge_shows_it_again(
        self, client, signed_in, define_badge
    ) -> None:
        solo = define_badge("solo")
        award(signed_in, solo, hidden=True)

        client.post(choice_url("solo", "feature"), {"on": "1"})

        assert flags(signed_in, solo) == [(True, False)]

    def test_showing_a_hidden_badge_again_keeps_it_unfeatured(
        self, client, signed_in, define_badge
    ) -> None:
        solo = define_badge("solo")
        award(signed_in, solo, hidden=True)

        response = client.post(choice_url("solo", "hide"), {"on": "0"})

        assert flags(signed_in, solo) == [(False, False)]
        assert levels(response) == [messages.SUCCESS]

    def test_a_choice_leaves_other_people_and_other_badges_alone(
        self, client, signed_in, define_badge
    ) -> None:
        solo = define_badge("solo")
        other = define_badge("other")
        someone = UserFactory()
        award(signed_in, solo)
        award(signed_in, other)
        award(someone, solo)

        client.post(choice_url("solo", "feature"), {"on": "1"})

        assert flags(someone, solo) == [(False, False)]
        assert flags(signed_in, other) == [(False, False)]

    def test_a_badge_that_cannot_be_changed_gets_one_answer(
        self, client, signed_in, define_badge
    ) -> None:
        unheld = define_badge("unheld")
        gone = define_badge("gone")
        award(signed_in, gone)
        gone.enabled = False
        gone.save()
        someone = UserFactory()
        Award.objects.grant(someone, unheld)

        responses, answered = [], []
        for slug in ("unheld", "gone", "no-such-badge"):
            responses.append(client.post(choice_url(slug, "feature"), {"on": "1"}))
            answered.append(client.get(PAGE_URL).context["messages"])

        assert {(r.status_code, r.url) for r in responses} == {(302, PAGE_URL)}
        assert [[m.level for m in shown] for shown in answered] == [
            [messages.WARNING]
        ] * 3
        assert flags(signed_in, gone) == [(False, False)]
        assert flags(someone, unheld) == [(False, False)]

    def test_a_person_at_the_limit_can_still_stop_featuring_a_badge(
        self, client, signed_in, define_badge, settings
    ) -> None:
        settings.MVP_COMMUNITY_BADGES = {"featured_limit": 2}
        first = define_badge("first")
        second = define_badge("second")
        award(signed_in, first, featured=True)
        award(signed_in, second, featured=True)

        response = client.post(choice_url("first", "feature"), {"on": "0"})

        assert flags(signed_in, first) == [(False, False)]
        assert flags(signed_in, second) == [(True, False)]
        assert levels(response) == [messages.SUCCESS]

    def test_a_badge_that_cannot_be_changed_gets_the_same_message_each_time(
        self, client, signed_in, define_badge
    ) -> None:
        unheld = define_badge("unheld")
        gone = define_badge("gone")
        award(signed_in, gone)
        gone.enabled = False
        gone.save()
        Award.objects.grant(UserFactory(), unheld)

        answered = []
        for slug in ("unheld", "gone", "no-such-badge"):
            client.post(choice_url(slug, "feature"), {"on": "1"})
            answered.append(list(client.get(PAGE_URL).context["messages"]))

        assert answered[0]
        assert answered[0] == answered[1] == answered[2]

    @pytest.mark.parametrize(
        "path",
        [
            "account/badges/solo/feature/extra/",
            "account/badges/solo/xfeature/",
            "xaccount/badges/solo/feature/",
        ],
    )
    def test_the_choice_route_matches_nothing_longer_or_prefixed(self, path) -> None:
        with pytest.raises(Resolver404):
            resolve(f"/{path}")

        assert resolve("/account/badges/solo/feature/").url_name == "choice"

    def test_a_get_changes_nothing(self, client, signed_in, define_badge) -> None:
        solo = define_badge("solo")
        award(signed_in, solo)

        response = client.get(choice_url("solo", "feature") + "?on=1")

        assert response.status_code == 405
        assert flags(signed_in, solo) == [(False, False)]

    def test_a_person_not_signed_in_is_sent_to_sign_in_and_nothing_changes(
        self, client, person, define_badge
    ) -> None:
        solo = define_badge("solo")
        award(person, solo)

        response = client.post(choice_url("solo", "feature"), {"on": "1"})

        assert response.status_code == 302
        assert response.url.startswith(resolve_url("account_login"))
        assert flags(person, solo) == [(False, False)]

    def test_only_feature_and_hide_are_choices(self, signed_in) -> None:
        assert choice_url("solo", "feature")
        assert choice_url("solo", "hide")
        with pytest.raises(NoReverseMatch):
            choice_url("solo", "delete")

    @pytest.mark.parametrize(
        ("fields", "limit", "choice", "value"),
        [
            ({}, 3, "feature", "1"),
            ({}, 0, "feature", "1"),
            ({"featured": True}, 3, "feature", "0"),
            ({}, 3, "hide", "1"),
            ({"hidden": True}, 3, "hide", "0"),
        ],
    )
    def test_each_choice_is_a_button_whose_form_posts_it_with_the_value_on_the_button(
        self, client, signed_in, define_badge, settings, fields, limit, choice, value
    ) -> None:
        settings.MVP_COMMUNITY_BADGES = {"featured_limit": limit}
        award(signed_in, define_badge("solo"), **fields)

        row = BeautifulSoup(client.get(PAGE_URL).content, "html.parser").find(
            id="badge-solo"
        )

        buttons = [
            button
            for button in row.find_all("button", attrs={"form": True})
            if button["name"] == "on"
            and row.find("form", id=button["form"])["action"]
            == choice_url("solo", choice)
        ]
        assert [button["value"] for button in buttons] == [value]
        assert buttons[0]["type"] == "submit"


LIST_URL = "/badges/"
NIGHT = [Tier(1, "Dusk"), Tier(5, "Midnight")]


def set_count(badge, count):
    type(badge).objects.filter(pk=badge.pk).update(award_count=count)


class TestBadgeListView:
    def test_anyone_sees_each_enabled_badge_once_most_people_first_then_slug(
        self, client, define_badge
    ) -> None:
        for slug, count in [("b", 2), ("a", 2), ("top", 9), ("none", 0)]:
            set_count(define_badge(slug), count)
        off = define_badge("off")
        set_count(off, 50)
        off.enabled = False
        off.save()

        response = client.get(LIST_URL)

        listed = [badge.slug for badge in response.context["page_obj"]]
        assert listed == ["top", "a", "b", "none"]
        assert 'id="badge-off"' not in response.content.decode()

    def test_a_badge_with_several_tiers_lists_them_and_one_with_a_tier_does_not(
        self, client, define_badge
    ) -> None:
        define_badge("ladder", tiers=LADDER)
        define_badge("solo")

        page = BeautifulSoup(client.get(LIST_URL).content, "html.parser")

        ladder = page.find(id="badge-ladder")
        assert [
            li["data-tier"] for li in ladder.find_all("li", attrs={"data-tier": True})
        ] == ["1", "2", "3"]
        assert not page.find(id="badge-solo").find_all("li", attrs={"data-tier": True})

    def test_a_person_sees_their_highest_tier_and_which_tiers_they_reached(
        self, client, signed_in, define_badge
    ) -> None:
        ladder = define_badge("ladder", tiers=LADDER)
        other = define_badge("other", tiers=LADDER)
        award(signed_in, ladder, tier=1)
        award(signed_in, ladder, tier=2)

        response = client.get(LIST_URL)

        assert response.context["held"] == {ladder.pk: ladder.tier(2)}
        page = BeautifulSoup(response.content, "html.parser")
        mine, rest = page.find(id="badge-ladder"), page.find(id="badge-other")
        assert mine["data-held"] == "2"
        assert [
            li["data-reached"] for li in mine.find_all("li", attrs={"data-tier": True})
        ] == ["true", "true", "false"]
        assert rest["data-held"] == ""
        assert {
            li["data-reached"] for li in rest.find_all("li", attrs={"data-tier": True})
        } == {"false"}
        assert other.pk not in response.context["held"]

    def test_someone_not_signed_in_gets_the_page_without_any_persons_tiers(
        self, client, person, define_badge
    ) -> None:
        award(person, define_badge("ladder", tiers=LADDER))

        response = client.get(LIST_URL)

        assert response.status_code == 200
        assert response.context["held"] == {}
        assert (
            BeautifulSoup(response.content, "html.parser").find(id="badge-ladder")[
                "data-held"
            ]
            == ""
        )

    def test_a_secret_badge_is_told_to_nobody_who_does_not_hold_it(
        self, client, person, define_badge
    ) -> None:
        secret = define_badge(
            "night-owl",
            name="Night Owl",
            description="Posted after midnight.",
            icon="badges.night",
            secret=True,
            tiers=NIGHT,
        )
        define_badge("plain", name="Plain", tiers=[1])
        stranger = UserFactory()
        award(person, secret)
        set_count(secret, 12)
        secret_words = (
            "Night Owl",
            "Posted after midnight",
            "night-owl",
            "badges.night",
            "Dusk",
            "Midnight",
        )

        pages = {"signed out": client.get(LIST_URL).content.decode()}
        client.force_login(stranger)
        pages["not holding it"] = client.get(LIST_URL).content.decode()

        for who, page in pages.items():
            for word in secret_words:
                assert word not in page, f"{word} shown to someone {who}"
            assert 'data-locked="true"' in page
            assert 'data-count="12"' in page

        client.force_login(person)
        page = client.get(LIST_URL).content.decode()
        assert 'id="badge-night-owl"' in page
        for word in ("Night Owl", "Posted after midnight", "Dusk", "Midnight"):
            assert word in page
        assert 'data-locked="true"' not in page

    def test_a_secret_badge_icon_is_drawn_only_for_someone_who_holds_it(
        self, client, person, define_badge, settings
    ) -> None:
        secret = define_badge(
            "night-owl", icon="badges.popular", secret=True, tiers=NIGHT
        )
        icon_class = settings.EASY_ICONS["default"]["icons"]["badges.popular"]
        assert icon_class
        award(person, secret)
        set_count(secret, 12)

        pages = {"signed out": client.get(LIST_URL).content.decode()}
        client.force_login(UserFactory())
        pages["not holding it"] = client.get(LIST_URL).content.decode()

        for who, page in pages.items():
            assert 'data-locked="true"' in page
            assert icon_class not in page, f"icon drawn for someone {who}"
        client.force_login(person)
        assert icon_class in client.get(LIST_URL).content.decode()

    def test_more_than_thirty_badges_are_split_into_pages(
        self, client, define_badge
    ) -> None:
        for index in range(31):
            define_badge(f"badge-{index:02d}")

        first = client.get(LIST_URL).context["page_obj"]
        second = client.get(LIST_URL, {"page": 2}).context["page_obj"]

        assert (len(first), len(second), first.paginator.num_pages) == (30, 1, 2)

    def test_without_badges_the_page_still_renders(
        self, client, badge_registry
    ) -> None:
        response = client.get(LIST_URL)

        assert response.status_code == 200
        assert response.context["page_obj"].paginator.count == 0
        assert "data-held" not in response.content.decode()

    def test_a_signed_in_person_is_linked_to_their_badges_page(
        self, client, signed_in, define_badge
    ) -> None:
        define_badge("solo")

        assert PAGE_URL in links_in(client.get(LIST_URL).content.decode())

        client.logout()
        assert PAGE_URL not in links_in(client.get(LIST_URL).content.decode())

    def test_there_is_no_link_and_no_error_when_the_urls_are_not_included(
        self, client, signed_in, define_badge, settings
    ) -> None:
        define_badge("solo")
        settings.ROOT_URLCONF = "tests.urls_without_badges"

        response = client.get("/every-badge/")

        assert response.status_code == 200
        assert "/account/badges/" not in links_in(response.content.decode())

    def test_options_pass_through_as_view(self, client, db) -> None:
        response = client.get(reverse("badges_with_lead"))

        assert response.context["page"]["title_args"]["lead"] == "Every badge there is."

    @pytest.mark.parametrize("signed", [True, False])
    def test_the_page_runs_the_same_queries_for_three_badges_as_for_thirty(
        self, client, person, define_badge, signed
    ) -> None:
        if signed:
            client.force_login(person)

        def hold(count, prefix):
            for index in range(count):
                row = define_badge(
                    f"{prefix}-{index}",
                    tiers=LADDER if index % 2 else [1],
                    secret=index % 3 == 0,
                )
                if index % 4 == 0:
                    award(person, row)

        def queries():
            with CaptureQueriesContext(connection) as ran:
                assert client.get(LIST_URL).status_code == 200
            return len(ran)

        hold(3, "few")
        queries()
        few = queries()
        hold(27, "many")
        assert queries() == few


class TestBadgeListOverride:
    def test_the_project_page_replaces_the_packages(self, client, override, db) -> None:
        override("badges_list_page")

        page = client.get(LIST_URL).content.decode()

        assert 'data-override="badges_list_page"' in page
