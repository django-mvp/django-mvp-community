"""Models that activity can name but nobody can follow."""

from typing import ClassVar

from django.contrib.contenttypes.models import ContentType
from django.db.models import Model
from django.urls import URLPattern
from django.urls.resolvers import RegexPattern


class NotFollowable:
    """The models an activity entry may name and the follow routes must not accept.

    django-activity-stream lets anyone signed in follow any object of a
    registered model by its number, so a model registered only to be named in an
    entry would otherwise be followed, and read, by number.
    """

    models: ClassVar[set[type[Model]]] = set()

    @classmethod
    def add(cls, model):
        """Make a model not followable.

        Args:
            model: The model class.
        """
        cls.models.add(model)

    @classmethod
    def has_content_type(cls, content_type_id):
        """Say whether a content type, as the address gives it, is not followable.

        Args:
            content_type_id: The content type's primary key, as it appears in the
                address.

        Returns:
            True when the content type is a model added with ``add``. An id that
            names no content type is False, so the route's own view answers it.
        """
        try:
            model = ContentType.objects.get_for_id(content_type_id).model_class()
        except (ContentType.DoesNotExist, ValueError, TypeError):
            return False
        return model in cls.models


class FollowRoutePattern(RegexPattern):
    """A follow route's address, which matches nothing for a model not followable.

    The route keeps django-activity-stream's address, name and arguments, and a
    model that is not followable gets the same "page not found" as an address
    that leads nowhere.
    """

    def match(self, path):
        """Match the address, unless it is for a model that is not followable.

        Args:
            path: The address left to match.

        Returns:
            What ``RegexPattern.match`` returns, or None for a model that is not
            followable.
        """
        found = super().match(path)
        if found and NotFollowable.has_content_type(found[2]["content_type_id"]):
            return None
        return found

    @classmethod
    def guard(cls, route, view):
        """Return a copy of one of django-activity-stream's routes that uses this.

        Args:
            route: One of django-activity-stream's follow routes.
            view: The view to route to in place of django-activity-stream's.

        Returns:
            The same route, with the same name and arguments, leading to ``view``.
        """
        pattern = cls(
            route.pattern.regex.pattern, name=route.pattern.name, is_endpoint=True
        )
        return URLPattern(pattern, view, route.default_args, route.name)
