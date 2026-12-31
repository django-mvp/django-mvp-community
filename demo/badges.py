"""The demo's badges, one of each kind, for looking at the pages.

They are not part of the package's contract: the package's own tests define the
badges they need.
"""

from actstream.models import Follow
from django.db.models import Count
from django.utils import timezone

from demo.models import Comment, Post
from mvp_community.contrib import badges

# A post is popular once this many comments are on it.
POPULAR = 3


@badges.register
class Writer(badges.BadgeDefinition):
    """A milestone ladder over the posts a person writes."""

    slug = "writer"
    name = "Writer"
    description = "Write posts."
    icon = "badges.writer"
    tiers = [
        badges.Tier(1, "Bronze"),
        badges.Tier(10, "Silver"),
        badges.Tier(100, "Gold"),
    ]
    watches = {Post: "author"}

    def measure(self, user):
        """Count the person's posts."""
        return Post.objects.filter(author=user).count()


@badges.register
class Commenter(badges.BadgeDefinition):
    """A milestone ladder over comments on other people's posts."""

    slug = "commenter"
    name = "Commenter"
    description = "Comment on other people's posts."
    icon = "badges.comment"
    tiers = [
        badges.Tier(1, "Bronze"),
        badges.Tier(10, "Silver"),
        badges.Tier(50, "Gold"),
    ]
    watches = {Comment: "author"}

    def measure(self, user):
        """Count the person's comments on other people's posts."""
        return Comment.objects.filter(author=user).exclude(post__author=user).count()


@badges.register
class PopularPost(badges.BadgeDefinition):
    """Earned once per post, and taken back when the post loses its comments."""

    slug = "popular-post"
    name = "Popular post"
    description = f"Write a post with {POPULAR} comments."
    icon = "badges.popular"
    per_object = True
    revocable = True
    watches = {Post: "author", Comment: "post__author"}

    def objects(self, user):
        """Return the person's posts with enough comments."""
        return (
            Post.objects.filter(author=user)
            .annotate(comment_count=Count("comments"))
            .filter(comment_count__gte=POPULAR)
        )


@badges.register
class NightOwl(badges.BadgeDefinition):
    """A secret badge, shown only to the people who hold it."""

    slug = "night-owl"
    name = "Night owl"
    description = "Write a post between midnight and 4 in the morning."
    icon = "badges.night"
    secret = True
    watches = {Post: "author"}

    def measure(self, user):
        """Count the person's posts written in the small hours, in their time."""
        posts = Post.objects.filter(author=user).values_list("created", flat=True)
        return sum(1 for created in posts if timezone.localtime(created).hour < 4)


@badges.register
class WellConnected(badges.BadgeDefinition):
    """A badge most people are part of the way to."""

    slug = "well-connected"
    name = "Well connected"
    description = "Follow 5 people or groups."
    icon = "people"
    tiers = [5]
    watches = {Follow: "user"}

    def measure(self, user):
        """Count what the person follows."""
        return Follow.objects.filter(user=user).count()


@badges.register
class WellDiscussed(badges.BadgeDefinition):
    """Comments received, across every post a person wrote."""

    slug = "well-discussed"
    name = "Well discussed"
    description = "Get 25 comments on your posts."
    icon = "badges.popular"
    tiers = [25]
    watches = {Comment: "post__author"}

    def measure(self, user):
        """Count the comments on the person's posts."""
        return Comment.objects.filter(post__author=user).count()


@badges.register
class ThreadStarter(badges.BadgeDefinition):
    """How many different people have commented on a person's posts."""

    slug = "thread-starter"
    name = "Thread starter"
    description = "Get comments from 10 different people."
    icon = "badges.comment"
    tiers = [10]
    watches = {Comment: "post__author"}

    def measure(self, user):
        """Count the other people who commented on the person's posts."""
        return (
            Comment.objects.filter(post__author=user)
            .exclude(author=user)
            .values("author")
            .distinct()
            .count()
        )
