"""The tag a project's own template uses to read one person's badges."""

from django.contrib.auth.models import AnonymousUser
from django.template import Context, Template
from django.test import RequestFactory

from mvp_community.contrib.badges.models import Award
from mvp_community.contrib.badges.people import PersonBadges
from tests.factories import UserFactory

SOURCE = "{% load mvp_community_badges %}{% person_badges person as theirs %}"


def gather(person, **context) -> PersonBadges:
    """Run the tag as a template does and return what it gave."""
    drawn = Context({"person": person, **context})
    Template(SOURCE).render(drawn)
    return drawn["theirs"]


def request_for(user):
    request = RequestFactory().get("/")
    request.user = user
    return request


class TestPersonBadges:
    def test_it_gives_the_badges_of_the_person_asked_for(self, person) -> None:
        theirs = gather(person, request=request_for(UserFactory()))

        assert isinstance(theirs, PersonBadges)
        assert theirs.user == person

    def test_the_viewer_is_the_signed_in_person_of_the_request(self, person) -> None:
        viewer = UserFactory()

        theirs = gather(person, request=request_for(viewer))

        assert theirs.viewer == viewer

    def test_a_signed_out_request_and_a_missing_request_give_a_signed_out_viewer(
        self, person
    ) -> None:
        signed_out = gather(person, request=request_for(AnonymousUser()))
        no_request = gather(person)

        assert signed_out.viewer.is_authenticated is False
        assert no_request.viewer.is_authenticated is False

    def test_what_it_features_is_what_the_viewer_may_see(
        self, person, define_badge
    ) -> None:
        secret = define_badge("secret", secret=True)
        Award.objects.filter(pk=Award.objects.grant(person, secret).pk).update(
            featured=True
        )

        seen_by_stranger = gather(person, request=request_for(UserFactory()))
        seen_by_person = gather(person, request=request_for(person))

        assert seen_by_stranger.featured_to_viewer == []
        assert [e.badge.slug for e in seen_by_person.featured_to_viewer] == ["secret"]
