"""How a badge is defined in code: its tiers, and whom a watched object is about."""

from types import SimpleNamespace

import pytest

from mvp_community.contrib.badges.definitions import BadgeDefinition, Tier


class Post:
    """A watched model: it has an author."""

    def __init__(self, author):
        self.author = author


class Comment:
    """A watched model that reaches the person through a post."""

    def __init__(self, post):
        self.post = post


def definition(**attributes) -> BadgeDefinition:
    """Build a badge definition with these class attributes."""
    return type("Defined", (BadgeDefinition,), {"slug": "defined", **attributes})()


class TestGetTiers:
    def test_tiers_come_sorted_by_threshold(self) -> None:
        tiers = definition(tiers=[100, 1, 10]).get_tiers()

        assert [(t.number, t.threshold) for t in tiers] == [(1, 1), (2, 10), (3, 100)]

    def test_a_tier_without_a_name_is_named_from_its_position(self) -> None:
        tiers = definition(tiers=[1, Tier(10, "Silver"), 100]).get_tiers()

        assert [str(t.name) for t in tiers] == ["Tier 1", "Silver", "Tier 3"]

    def test_colours_run_from_the_top_of_the_ladder_down(self) -> None:
        tiers = definition(tiers=[1, 10, 100]).get_tiers()

        assert [t.variant for t in tiers] == ["secondary", "info", "warning"]

    def test_a_ladder_longer_than_the_colours_ends_on_the_last_one(self) -> None:
        tiers = definition(tiers=[1, 2, 3, 4, 5, 6]).get_tiers()

        assert [t.variant for t in tiers] == [
            "neutral",
            "neutral",
            "neutral",
            "secondary",
            "info",
            "warning",
        ]

    def test_a_tier_that_sets_a_colour_keeps_it(self) -> None:
        tiers = definition(tiers=[1, Tier(10, variant="error")]).get_tiers()

        assert [t.variant for t in tiers] == ["info", "error"]

    def test_a_single_tier_is_primary(self) -> None:
        (tier,) = definition(tiers=[1]).get_tiers()

        assert tier.variant == "primary"

    @pytest.mark.parametrize(
        ("tiers", "shown"), [([1], False), ([1, 10], True)], ids=["one", "several"]
    )
    def test_tiers_are_shown_only_when_there_is_more_than_one(
        self, tiers, shown
    ) -> None:
        assert [t.shown for t in definition(tiers=tiers).get_tiers()] == [shown] * len(
            tiers
        )


class TestUsersFor:
    def test_it_follows_a_path_of_one_step(self) -> None:
        author = SimpleNamespace()
        badge = definition(watches={Post: "author"})

        assert badge.users_for(Post(author)) == [author]

    def test_it_follows_a_path_through_a_relation(self) -> None:
        author = SimpleNamespace()
        badge = definition(watches={Comment: "post__author"})

        assert badge.users_for(Comment(Post(author))) == [author]

    @pytest.mark.parametrize(
        "instance", [Comment(Post(None)), Comment(None)], ids=["no author", "no post"]
    )
    def test_it_returns_nobody_when_the_path_leads_to_none(self, instance) -> None:
        badge = definition(watches={Comment: "post__author"})

        assert badge.users_for(instance) == []

    def test_it_returns_nobody_for_a_model_the_badge_does_not_watch(self) -> None:
        badge = definition(watches={Post: "author"})

        assert badge.users_for(Comment(Post(SimpleNamespace()))) == []


class TestMeasuring:
    @pytest.mark.parametrize("method", ["measure", "objects"])
    def test_a_badge_that_does_not_write_it_says_which_is_missing(self, method) -> None:
        with pytest.raises(NotImplementedError, match=f"Defined needs {method}"):
            getattr(definition(), method)(SimpleNamespace())
