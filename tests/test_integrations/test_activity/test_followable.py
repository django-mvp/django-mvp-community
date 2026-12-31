"""A badge can be named in activity, and nobody can follow it by its number."""

import pytest
from actstream.models import Action, Follow
from django.contrib.contenttypes.models import ContentType
from django.urls import reverse

from mvp_community.contrib.badges.models import Badge

ROUTES = [
    "actstream_follow",
    "actstream_follow_all",
    "actstream_unfollow",
    "actstream_unfollow_all",
]
FOLLOWING_URL = reverse("mvp_community_activity:following")


def address_of(name: str, obj) -> str:
    return reverse(name, args=[ContentType.objects.get_for_model(obj).pk, obj.pk])


@pytest.fixture
def hidden_badges(define_badge):
    """A secret badge and a turned-off one."""
    secret = define_badge("insider", name="Insider Secret Name", secret=True)
    off = define_badge("retired", name="Retired Badge Name")
    Badge.objects.filter(pk=off.pk).update(enabled=False)
    return [secret, off]


class TestFollowRoutes:
    @pytest.mark.parametrize("name", ROUTES)
    def test_a_badge_is_not_found_whatever_its_state(
        self, client, signed_in, hidden_badges, name
    ) -> None:
        statuses = [client.post(address_of(name, badge)) for badge in hidden_badges]

        assert [response.status_code for response in statuses] == [404, 404]

    def test_following_a_badge_stores_nothing_and_names_it_nowhere(
        self, client, signed_in, hidden_badges
    ) -> None:
        for badge in hidden_badges:
            client.post(address_of("actstream_follow_all", badge))

        page = client.get(FOLLOWING_URL).content.decode()
        assert (Follow.objects.count(), Action.objects.count()) == (0, 0)
        assert "Insider Secret Name" not in page
        assert "Retired Badge Name" not in page

    def test_a_person_can_still_be_followed(self, client, signed_in, group) -> None:
        response = client.post(address_of("actstream_follow_all", group))

        assert response.status_code == 201
        assert Follow.objects.filter(user=signed_in).count() == 1

    def test_a_content_type_that_does_not_exist_is_the_view_s_own_not_found(
        self, client, signed_in
    ) -> None:
        response = client.post(reverse("actstream_follow", args=[999999, 1]))

        assert response.status_code == 404


class TestFollowControl:
    def test_a_badge_is_not_found_whatever_its_state(
        self, client, signed_in, hidden_badges
    ) -> None:
        statuses = [
            client.get(
                reverse(
                    "mvp_community_activity:follow_control",
                    args=[ContentType.objects.get_for_model(badge).pk, badge.pk],
                )
            ).status_code
            for badge in hidden_badges
        ]

        assert statuses == [404, 404]
