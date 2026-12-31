"""The demo's badges, one of each kind, so every state of the pages can be seen."""

from actstream.models import Follow
from django.db.models import Count, Q
from django.utils import timezone

from demo.models import Comment, Post
from mvp_community.contrib import badges

POPULAR = 5


@badges.register
class FirstPost(badges.BadgeDefinition):
    """A one-off badge: a single tier at 1."""

    slug = "first-post"
    name = "First post"
    description = "Write your first post."
    icon = "badges.post"
    watches = {Post: "author"}

    def measure(self, user):
        """Count the person's posts."""
        return Post.objects.filter(author=user).count()


@badges.register
class Writer(badges.BadgeDefinition):
    """A milestone ladder."""

    slug = "writer"
    name = "Writer"
    description = "Write posts."
    icon = "badges.writer"
    tiers = [
        badges.Tier(5, "Bronze"),
        badges.Tier(25, "Silver"),
        badges.Tier(100, "Gold"),
    ]
    watches = {Post: "author"}

    def measure(self, user):
        """Count the person's posts."""
        return Post.objects.filter(author=user).count()


@badges.register
class Commenter(badges.BadgeDefinition):
    """A milestone ladder over comments."""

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
    """Earned once per post, and taken back when the post goes."""

    slug = "popular-post"
    name = "Popular post"
    description = f"Write a post that {POPULAR} other people comment on."
    icon = "badges.popular"
    per_object = True
    revocable = True
    watches = {Post: "author", Comment: "post__author"}

    def objects(self, user):
        """Return the person's posts with enough commenters."""
        return (
            Post.objects.filter(author=user)
            .annotate(
                people=Count(
                    "comments__author", filter=~Q(comments__author=user), distinct=True
                )
            )
            .filter(people__gte=POPULAR)
        )


@badges.register
class WellConnected(badges.BadgeDefinition):
    """A badge most people are part of the way to."""

    slug = "well-connected"
    name = "Well connected"
    description = "Follow 5 people or groups."
    icon = "badges.connected"
    tiers = [5]
    watches = {Follow: "user"}

    def measure(self, user):
        """Count what the person follows."""
        return Follow.objects.filter(user=user).count()


@badges.register
class NightOwl(badges.BadgeDefinition):
    """A secret badge."""

    slug = "night-owl"
    name = "Night owl"
    description = "Write a post between midnight and 4 in the morning."
    icon = "badges.night"
    secret = True
    watches = {Post: "author"}

    def measure(self, user):
        """Count the person's posts written in the small hours, in their time."""
        posts = Post.objects.filter(author=user)
        return sum(1 for p in posts if timezone.localtime(p.created).hour < 4)


@badges.register
class ConversationStarter(badges.BadgeDefinition):
    """A secret badge nobody has earned."""

    slug = "conversation-starter"
    name = "Conversation starter"
    description = "Write a post that 20 other people comment on."
    icon = "badges.conversation"
    secret = True
    watches = {Comment: "post__author"}

    def measure(self, user):
        """Return the most commenters any one of the person's posts has."""
        counts = (
            Post.objects.filter(author=user)
            .annotate(
                people=Count(
                    "comments__author", filter=~Q(comments__author=user), distinct=True
                )
            )
            .values_list("people", flat=True)
        )
        return 1 if any(c >= 20 for c in counts) else 0
