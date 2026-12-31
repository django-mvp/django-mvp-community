"""The badge components, rendered through a template string as a project places them."""

import copy
from html.parser import HTMLParser
from pathlib import Path

import pytest
from django.contrib.auth.models import AnonymousUser
from django.test import RequestFactory
from django.urls import reverse

import mvp_community.contrib.badges as badges_app
from mvp_community.contrib.badges.definitions import Tier
from mvp_community.contrib.badges.models import Award
from mvp_community.contrib.badges.people import PersonBadges
from tests.factories import PostFactory, UserFactory

OVERRIDES = Path(__file__).resolve().parent.parent / "templates" / "overrides"
PREFIX = "c-mvp_community.badges"
LADDER = [Tier(1, "Bronze"), Tier(5, "Silver"), Tier(10, "Gold")]


class Tag:
    """One element of a rendered page: its name, attributes and the text inside."""

    def __init__(self, name, attrs, hidden):
        self.name = name
        self.attrs = dict(attrs)
        self.hidden = hidden
        self.text = ""

    @property
    def classes(self):
        return self.attrs.get("class", "").split()


class Page(HTMLParser):
    """A rendered page, read into its elements in document order."""

    def __init__(self, markup):
        super().__init__()
        self.tags = []
        self.open = []
        self.feed(markup)

    def handle_starttag(self, name, attrs):
        inside_hidden = any(tag.attrs.get("aria-hidden") == "true" for tag in self.open)
        tag = Tag(
            name, attrs, inside_hidden or dict(attrs).get("aria-hidden") == "true"
        )
        self.tags.append(tag)
        if name not in {"i", "br", "input", "img"}:
            self.open.append(tag)

    def handle_endtag(self, name):
        for index in range(len(self.open) - 1, -1, -1):
            if self.open[index].name == name:
                del self.open[index:]
                return

    def handle_data(self, data):
        for tag in self.open:
            tag.text += data

    def find(self, name, **attrs):
        return [
            tag
            for tag in self.tags
            if tag.name == name and all(tag.attrs.get(k) == v for k, v in attrs.items())
        ]

    def having_class(self, name):
        return [tag for tag in self.tags if name in tag.classes]


@pytest.fixture
def override(settings):
    """Put one override directory ahead of the package's templates."""

    def use(name: str) -> None:
        templates = copy.deepcopy(settings.TEMPLATES)
        templates[0]["DIRS"] = [*templates[0]["DIRS"], OVERRIDES / name]
        settings.TEMPLATES = templates

    return use


@pytest.fixture
def ladder(define_badge):
    return define_badge("ladder", name="Commenter", tiers=LADDER)


@pytest.fixture
def entry(ladder, person):
    """The person's badge, as the pages hand it to a component."""
    Award.objects.grant(person, ladder, tier=2)
    return PersonBadges(person).earned[0]


class TestMedal:
    def test_it_draws_the_icon_in_a_decoration_hidden_from_assistive_technology(
        self, render
    ) -> None:
        page = Page(render(f'<{PREFIX}.medal icon="badges.featured" earned />'))

        (icon,) = page.having_class("bi-star-fill")
        assert icon.hidden is True

    def test_it_draws_the_tiers_colour_when_earned_and_none_when_not(
        self, render
    ) -> None:
        earned = Page(render(f'<{PREFIX}.medal variant="warning" earned />'))
        unearned = Page(render(f'<{PREFIX}.medal variant="warning" />'))

        assert earned.having_class("bg-warning")
        assert not unearned.having_class("bg-warning")

    def test_a_locked_medal_draws_the_lock_and_not_the_badges_icon(
        self, render
    ) -> None:
        page = Page(render(f'<{PREFIX}.medal icon="badges.featured" locked />'))

        assert page.having_class("bi-lock-fill")
        assert not page.having_class("bi-star-fill")


class TestTier:
    def test_it_names_the_tier_and_carries_its_colour(self, render, ladder) -> None:
        silver = ladder.tier(2)

        page = Page(render(f'<{PREFIX}.tier :tier="tier" />', tier=silver))

        (label,) = page.having_class("badge")
        assert label.text.strip() == "Silver"
        assert f"badge-{silver.variant}" in label.classes

    def test_it_can_add_the_threshold_and_be_drawn_as_an_outline(
        self, render, ladder
    ) -> None:
        silver = ladder.tier(2)

        page = Page(
            render(f'<{PREFIX}.tier :tier="tier" threshold outline />', tier=silver)
        )

        (label,) = page.having_class("badge")
        assert "Silver" in label.text
        assert str(silver.threshold) in label.text
        assert "badge-outline" in label.classes

    def test_it_draws_nothing_without_a_tier(self, render) -> None:
        assert render(f"<{PREFIX}.tier />").strip() == ""


class TestBadge:
    def test_it_draws_the_medal_the_name_and_the_tier_of_a_badge_with_several(
        self, render, entry
    ) -> None:
        page = Page(
            render(
                f'<{PREFIX}.badge :badge="badge" :tier="tier" />',
                badge=entry.badge,
                tier=entry.tier,
            )
        )

        assert page.having_class("bi-award")
        assert [tag.text.strip() for tag in page.having_class("font-medium")] == [
            "Commenter"
        ]
        assert [tag.text.strip() for tag in page.having_class("badge")] == ["Silver"]

    def test_it_leaves_out_the_tier_of_a_badge_with_only_one(
        self, render, define_badge
    ) -> None:
        solo = define_badge("solo", name="Founder")

        page = Page(
            render(
                f'<{PREFIX}.badge :badge="badge" :tier="tier" />',
                badge=solo,
                tier=solo.tier(1),
            )
        )

        assert not page.having_class("badge")

    def test_it_says_how_many_times_only_when_more_than_once(
        self, render, define_badge
    ) -> None:
        solo = define_badge("solo")
        source = f'<{PREFIX}.badge :badge="badge" :times="times" />'

        thrice = Page(render(source, badge=solo, times=3))
        once = Page(render(source, badge=solo, times=1))

        (count,) = thrice.having_class("badge")
        assert "3" in count.text
        assert once.having_class("badge") == []

    def test_it_escapes_the_name(self, render, define_badge) -> None:
        sneaky = define_badge("sneaky", name="<b>Bold</b>")

        markup = render(f'<{PREFIX}.badge :badge="badge" />', badge=sneaky)

        assert "<b>Bold</b>" not in markup


class TestList:
    def test_it_draws_each_badge_in_a_wrapping_row_in_the_order_given(
        self, render, define_badge, person
    ) -> None:
        names = ["First", "Second"]
        for slug, name in zip(["one", "two"], names, strict=True):
            Award.objects.grant(person, define_badge(slug, name=name))
        earned = PersonBadges(person).earned

        page = Page(render(f'<{PREFIX}.list :entries="entries" />', entries=earned))

        (row,) = page.find("ul")
        assert "flex-wrap" in row.classes
        items = page.find("li")
        assert [item.text.strip() for item in items] == [
            entry.badge.display_name for entry in earned
        ]

    def test_it_draws_nothing_for_an_empty_list(self, render) -> None:
        assert render(f'<{PREFIX}.list :entries="entries" />', entries=[]).strip() == ""


class TestProgress:
    def test_it_shows_the_numbers_as_text_and_in_a_progress_element(
        self, render, ladder
    ) -> None:
        gold = ladder.tier(3)

        page = Page(render(f'<{PREFIX}.progress :tier="tier" :value="7" />', tier=gold))

        (bar,) = page.find("progress")
        assert (bar.attrs["value"], bar.attrs["max"]) == ("7", str(gold.threshold))
        (numbers,) = [
            tag for tag in page.find("span") if "7" in tag.text and "10" in tag.text
        ]
        assert numbers.hidden is True

    def test_the_bar_stops_at_the_threshold_while_the_text_keeps_the_value(
        self, render, ladder
    ) -> None:
        gold = ladder.tier(3)

        page = Page(
            render(f'<{PREFIX}.progress :tier="tier" :value="14" />', tier=gold)
        )

        (bar,) = page.find("progress")
        assert bar.attrs["value"] == bar.attrs["max"] == "10"
        assert any("14" in tag.text for tag in page.find("span"))

    def test_it_names_the_tier_only_when_the_badge_has_several(
        self, render, ladder, define_badge
    ) -> None:
        solo = define_badge("solo", tiers=[10])
        source = f'<{PREFIX}.progress :tier="tier" :value="2" />'

        several = Page(render(source, tier=ladder.tier(3)))
        single = Page(render(source, tier=solo.tier(1)))

        assert [tag.text.strip() for tag in several.having_class("badge")] == ["Gold"]
        assert single.having_class("badge") == []

    def test_the_progress_element_has_an_accessible_name_with_the_value_and_threshold(
        self, render, ladder
    ) -> None:
        gold = ladder.tier(3)

        page = Page(render(f'<{PREFIX}.progress :tier="tier" :value="7" />', tier=gold))

        (bar,) = page.find("progress")
        label = bar.attrs.get("aria-label", "")
        assert "7" in label
        assert str(gold.threshold) in label

    def test_it_draws_nothing_without_a_tier(self, render) -> None:
        assert render(f'<{PREFIX}.progress :value="2" />').strip() == ""


class TestOverrides:
    @pytest.mark.parametrize("name", ["medal", "tier", "badge", "list", "progress"])
    def test_a_project_template_replaces_the_one_component(
        self, name, render, override, ladder
    ) -> None:
        source = f'<{PREFIX}.{name} :tier="tier" :badge="badge" :entries="entries" />'
        context = {"tier": ladder.tier(2), "badge": ladder, "entries": [object()]}
        override(f"badges_{name}")

        replaced = Page(render(source, **context))

        assert replaced.find("div", **{"data-override": f"badges_{name}"})

    def test_the_other_components_are_drawn_as_before(
        self, render, override, ladder
    ) -> None:
        override("badges_medal")

        page = Page(render(f'<{PREFIX}.badge :badge="badge" />', badge=ladder))

        assert page.having_class("font-medium")
        assert page.find("div", **{"data-override": "badges_medal"})


class TestCard:
    @pytest.fixture
    def secret(self, define_badge):
        return define_badge(
            "night-owl",
            name="Night Owl",
            description="Posted after midnight.",
            icon="badges.night",
            secret=True,
            tiers=LADDER,
        )

    def draw(self, render, badge, held=None, count=4):
        badge.award_count = count
        return render(
            f'<{PREFIX}.card :badge="badge" :held="held" />', badge=badge, held=held
        )

    def test_it_shows_the_name_the_description_and_how_many_hold_it(
        self, render, define_badge
    ) -> None:
        badge = define_badge("solo", name="Solo", description="Do it once.")

        markup = self.draw(render, badge, count=7)

        assert "Solo" in markup
        assert "Do it once." in markup
        assert "7" in Page(markup).find("span", **{"data-count": "7"})[0].text

    def test_it_lists_the_tiers_with_thresholds_only_for_a_badge_with_several(
        self, render, define_badge, ladder
    ) -> None:
        several = Page(self.draw(render, ladder))
        one = Page(self.draw(render, define_badge("solo")))

        assert [
            t.attrs["data-tier"] for t in several.find("li") if "data-tier" in t.attrs
        ] == ["1", "2", "3"]
        assert "Silver" in several.find("li", **{"data-tier": "2"})[0].text
        assert "5" in several.find("li", **{"data-tier": "2"})[0].text
        assert not [t for t in one.find("li") if "data-tier" in t.attrs]

    def test_it_tells_reached_tiers_from_the_rest_by_data_and_by_text(
        self, render, ladder
    ) -> None:
        page = Page(self.draw(render, ladder, held=ladder.tier(2)))

        card = page.find("div", **{"data-held": "2"})
        reached = {
            tag.attrs["data-tier"]: tag.attrs["data-reached"]
            for tag in page.find("li")
            if "data-tier" in tag.attrs
        }
        assert card
        assert reached == {"1": "true", "2": "true", "3": "false"}
        assert "Reached" in page.find("li", **{"data-tier": "1"})[0].text
        assert "Reached" not in page.find("li", **{"data-tier": "3"})[0].text

    def test_a_viewer_without_the_badge_has_no_held_tier_and_nothing_reached(
        self, render, ladder
    ) -> None:
        page = Page(self.draw(render, ladder))

        assert [t.attrs["data-held"] for t in page.tags if "data-held" in t.attrs] == [
            ""
        ]
        assert {
            tag.attrs["data-reached"]
            for tag in page.find("li")
            if "data-tier" in tag.attrs
        } == {"false"}

    def test_a_secret_badge_the_viewer_lacks_shows_a_lock_and_its_count_only(
        self, render, secret
    ) -> None:
        markup = self.draw(render, secret, count=3)
        page = Page(markup)

        for hidden in (
            "Night Owl",
            "Posted after midnight",
            "night-owl",
            "badges.night",
            "bi-moon",
            "Bronze",
            "Silver",
            "Gold",
        ):
            assert hidden not in markup
        assert "Secret badge" in markup
        assert page.find("div", **{"data-locked": "true"})
        assert not [t for t in page.tags if "id" in t.attrs]
        assert "3" in page.find("span", **{"data-count": "3"})[0].text

    def test_a_secret_badge_the_viewer_holds_is_shown_in_full(
        self, render, secret
    ) -> None:
        markup = self.draw(render, secret, held=secret.tier(1))

        assert "Night Owl" in markup
        assert "Posted after midnight." in markup
        assert 'id="badge-night-owl"' in markup
        assert "Secret badge" not in markup

    def test_it_escapes_the_name(self, render, define_badge) -> None:
        badge = define_badge("tricky", name="<script>x</script>")

        markup = self.draw(render, badge)

        assert "<script>x</script>" not in markup
        assert "&lt;script&gt;" in markup


class TestCardOverride:
    def test_a_project_template_replaces_the_card(
        self, render, override, ladder
    ) -> None:
        override("badges_card")

        page = Page(render(f'<{PREFIX}.card :badge="badge" />', badge=ladder))

        assert page.find("div", **{"data-override": "badges_card"})


FEATURED = f'<{PREFIX}.featured :user="person" />'
CHOOSE_URL = "/account/badges/"


def request_for(user):
    request = RequestFactory().get("/")
    request.user = user
    return request


def feature(person, badge, tier=1, obj=None, **fields):
    """Give the person a tier of a badge and feature it, with any other choice."""
    given = Award.objects.grant(person, badge, tier=tier, obj=obj)
    Award.objects.filter(pk=given.pk).update(featured=True, **fields)
    return given


def links_to_choose(page):
    return [tag for tag in page.find("a") if tag.attrs.get("href") == CHOOSE_URL]


@pytest.fixture
def draw_for(render, person):
    """Draw the component for the person as a given viewer sees it."""

    def draw(viewer, **context):
        return render(FEATURED, person=person, request=request_for(viewer), **context)

    return draw


class TestFeatured:
    @pytest.fixture
    def featuring(self, define_badge, person):
        """Two shown badges, a hidden one and a turned-off one, all featured."""
        ladder = define_badge("ladder", name="Commenter", tiers=LADDER)
        popular = define_badge("popular", name="Crowd Pleaser", per_object=True)
        quiet = define_badge("quiet", name="Quiet One")
        off = define_badge("off", name="Switched Off")
        feature(person, ladder, tier=2)
        feature(person, popular, obj=PostFactory())
        feature(person, popular, obj=PostFactory())
        feature(person, popular, obj=PostFactory())
        feature(person, quiet, hidden=True)
        feature(person, off)
        off.enabled = False
        off.save()

    def test_it_draws_exactly_the_featured_badges_with_tier_and_times(
        self, draw_for, featuring
    ) -> None:
        page = Page(draw_for(UserFactory()))

        names = [tag.text.strip() for tag in page.having_class("font-medium")]
        assert sorted(names) == ["Commenter", "Crowd Pleaser"]
        silver = [tag.text.strip() for tag in page.having_class("badge")]
        assert "Silver" in silver
        assert any("3" in text for text in silver)

    def test_a_hidden_badge_and_a_turned_off_badge_are_left_out(
        self, draw_for, featuring
    ) -> None:
        markup = draw_for(UserFactory())

        assert "Quiet One" not in markup
        assert "Switched Off" not in markup

    @pytest.mark.parametrize("signed_in", [True, False])
    def test_it_draws_nothing_for_a_person_who_features_none(
        self, draw_for, define_badge, person, signed_in
    ) -> None:
        Award.objects.grant(person, define_badge("earned"))
        viewer = UserFactory() if signed_in else AnonymousUser()

        assert draw_for(viewer).strip() == ""

    def test_on_their_own_profile_it_links_to_the_badges_page_to_choose(
        self, draw_for, define_badge, person
    ) -> None:
        Award.objects.grant(person, define_badge("earned"))

        page = Page(draw_for(person))

        assert len(links_to_choose(page)) == 1

    def test_on_their_own_profile_with_nothing_earned_it_draws_nothing(
        self, draw_for, person
    ) -> None:
        assert draw_for(person).strip() == ""

    def test_on_their_own_profile_with_badges_featured_it_links_to_change_them(
        self, draw_for, featuring, person
    ) -> None:
        page = Page(draw_for(person))

        assert len(links_to_choose(page)) == 1
        assert page.having_class("font-medium")

    def test_another_viewer_is_not_offered_the_link(self, draw_for, featuring) -> None:
        assert links_to_choose(Page(draw_for(UserFactory()))) == []

    @pytest.mark.parametrize("featured", [True, False])
    def test_without_the_apps_urls_there_is_no_link_and_no_error(
        self, draw_for, define_badge, person, settings, featured
    ) -> None:
        badge = define_badge("earned", name="Earned One")
        if featured:
            feature(person, badge)
        else:
            Award.objects.grant(person, badge)
        settings.ROOT_URLCONF = "tests.urls_without_badges"

        markup = draw_for(person)

        assert CHOOSE_URL not in markup
        assert ("Earned One" in markup) is featured

    def test_it_escapes_the_name(self, draw_for, define_badge, person) -> None:
        feature(person, define_badge("sneaky", name="<b>Bold</b>"))

        markup = draw_for(UserFactory())

        assert "<b>Bold</b>" not in markup


class TestFeaturedSecret:
    SECRET = {
        "name": "Night Owl",
        "description": "Posted after midnight.",
        "icon": "badges.night",
    }

    @pytest.fixture
    def secret(self, define_badge, person):
        badge = define_badge("night-owl", secret=True, **self.SECRET)
        feature(person, badge)
        return badge

    def test_another_person_and_a_signed_out_visitor_see_none_of_it(
        self, draw_for, secret
    ) -> None:
        for viewer in (UserFactory(), AnonymousUser()):
            markup = draw_for(viewer)

            for word in ("Night Owl", "Posted after midnight.", "night-owl", "night"):
                assert word not in markup

    def test_the_person_and_someone_who_holds_it_see_it_in_full(
        self, draw_for, secret, person
    ) -> None:
        holder = UserFactory()
        Award.objects.grant(holder, secret)

        for viewer in (person, holder):
            markup = draw_for(viewer)

            assert "Night Owl" in markup
            assert "bi-moon-stars-fill" in markup


class TestFeaturedOnThePersonPage:
    def test_the_demos_person_page_draws_the_component(
        self, client, define_badge, person
    ) -> None:
        feature(person, define_badge("shown", name="Shown Badge"))

        page = client.get(reverse("person", args=[person.pk])).content.decode()

        assert "Shown Badge" in page

    def test_a_group_page_does_not(self, client, define_badge, person) -> None:
        feature(person, define_badge("shown", name="Shown Badge"))
        from django.contrib.auth.models import Group

        group = Group.objects.create(name="Readers")

        page = client.get(reverse("group", args=[group.pk])).content.decode()

        assert "Shown Badge" not in page


class TestFeaturedOverride:
    def test_a_project_template_replaces_the_featured_component(
        self, render, override, person
    ) -> None:
        override("badges_featured")

        page = Page(render(FEATURED, person=person, request=request_for(person)))

        assert page.find("div", **{"data-override": "badges_featured"})


class TestEveryComponent:
    # The ten the specification promises a project can replace, written out here
    # and never read from the directory they are checked against.
    PROMISED = [
        "medal",
        "tier",
        "badge",
        "list",
        "progress",
        "account_card",
        "award_row",
        "progress_row",
        "card",
        "featured",
    ]

    def test_the_app_ships_each_component_as_one_template(self) -> None:
        shipped = (
            Path(badges_app.__file__).parent
            / "templates"
            / "cotton"
            / "mvp_community"
            / "badges"
        )

        missing = [n for n in self.PROMISED if not (shipped / f"{n}.html").is_file()]

        assert missing == []
