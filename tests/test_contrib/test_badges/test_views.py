"""The Badges page in the Account Center."""

import copy
import re
from datetime import timedelta
from pathlib import Path

import pytest
from django.db import connection
from django.shortcuts import resolve_url
from django.test.utils import CaptureQueriesContext
from django.urls import reverse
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
