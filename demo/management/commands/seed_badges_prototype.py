"""Give the demo posts, comments and badges in every state.

regular.user has badges at different tiers, some in progress, a secret one,
one earned once per post three times, one awarded by hand, two featured and one
hidden. regular.user2 has nothing. staff.user can award badges in the admin.
"""

# ruff: noqa: S311 (random numbers here make demo data, never secrets)

import random
from datetime import timedelta

from actstream.models import Action
from django.conf import settings
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Permission
from django.core.management import call_command
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone
from generic_notifications.models import Notification

from demo.models import Comment, Post
from mvp_community.contrib import badges
from mvp_community.contrib.badges.checker import BadgeChecker
from mvp_community.contrib.badges.models import Award, Badge, Progress

TITLES = [
    "Five verbs I always mix up",
    "My first month of German",
    "Why the dative finally clicked",
    "Reading club notes: chapter one",
    "A pronunciation trick for ü",
    "What I learned from failing B1",
    "Podcasts that actually helped",
    "Flashcards: how many a day?",
    "Ordering coffee without panic",
    "The case for writing every day",
]


class Command(BaseCommand):
    """Rebuild the demo's posts, comments and badges."""

    help = "Create posts, comments and badges in every state for the badges prototype."

    def handle(self, *args, **options):
        """Refuse unless DEBUG is on, then rebuild in one transaction."""
        if not settings.DEBUG:
            raise CommandError("seed_badges_prototype only runs with DEBUG on.")
        # One transaction: SQLite waits for the disk after every commit, and the
        # announcements of new awards then go out once, at the end.
        with transaction.atomic():
            self.rebuild()

    def rebuild(self):
        """Create the accounts, posts, comments, badges and awards."""
        call_command("seed_demo", stdout=self.stdout)
        call_command("seed_activity", stdout=self.stdout)
        random.seed(31)
        users = get_user_model()
        regular = users.objects.get(email="regular.user@example.com")
        regular.first_name, regular.last_name = "Regular", "User"
        regular.save()
        second, _ = users.objects.get_or_create(
            username="regular.user2@example.com",
            defaults={"email": "regular.user2@example.com"},
        )
        second.set_password("password")
        second.first_name, second.last_name = "Second", "User"
        second.save()
        staff = users.objects.get(email="staff.user@example.com")
        staff.first_name, staff.last_name = "Staff", "User"
        staff.save()
        staff.user_permissions.add(
            *Permission.objects.filter(content_type__app_label="mvp_community_badges"),
            *Permission.objects.filter(codename="view_user"),
        )

        Award.objects.all().delete()
        Progress.objects.all().delete()
        Badge.objects.all().delete()
        Comment.objects.all().delete()
        Post.objects.all().delete()
        Notification.objects.filter(notification_type="badge_earned").delete()
        Action.objects.filter(verb="earned").delete()

        now = timezone.now()
        people = list(
            users.objects.exclude(pk__in=[second.pk, staff.pk]).exclude(
                email="super.user@example.com"
            )
        )
        others = [p for p in people if p != regular]
        anna = users.objects.get(email="anna@example.com")
        ben = users.objects.get(email="ben@example.com")

        posts = []

        def write(author, days_ago, hour=None):
            when = now - timedelta(days=days_ago, hours=random.randint(0, 12))
            if hour is not None:
                when = timezone.localtime(when).replace(hour=hour, minute=30)
            post = Post(author=author, title=random.choice(TITLES), created=when)
            posts.append(post)
            return post

        # regular.user: seven posts, one in the small hours.
        mine = [write(regular, 70 - n * 9) for n in range(6)] + [
            write(regular, 12, hour=1)
        ]
        # Anna writes a lot; the rest a little.
        for n in range(30):
            write(anna, 90 - n * 3)
        for n in range(6):
            write(ben, 60 - n * 8)
        for person in others[2:12]:
            for _ in range(random.randint(1, 3)):
                write(person, random.randint(1, 80))
        Post.objects.bulk_create(posts)

        comments = []

        def comment(author, post, days_after=1):
            comments.append(
                Comment(
                    author=author,
                    post=post,
                    created=min(post.created + timedelta(days=days_after), now),
                )
            )

        # Three of regular.user's posts are popular: six other people comment.
        for post in mine[:3]:
            for person in random.sample(others, 6):
                comment(person, post)
        # regular.user comments 23 times on other people's posts.
        theirs = [p for p in posts if p.author != regular]
        for n in range(23):
            comment(regular, theirs[n % len(theirs)], days_after=n % 5)
        for n in range(60):
            comment(anna, theirs[(n * 7) % len(theirs)])
        for n in range(12):
            comment(ben, theirs[(n * 5) % len(theirs)])
        for person in others[2:]:
            for _ in range(random.randint(0, 4)):
                comment(person, random.choice(theirs))
        Comment.objects.bulk_create(comments)

        # Badges created by staff in the admin.
        founder = Badge.objects.create(
            slug="founding-member",
            origin=Badge.Origin.ADMIN,
            name="Founding member",
            description="Joined while the site was new.",
            icon="badges.founder",
        )
        Badge.objects.create(
            slug="bug-hunter",
            origin=Badge.Origin.ADMIN,
            name="Bug hunter",
            description="Reported a bug that got fixed.",
            icon="badges.bug",
        )
        Badge.objects.create(
            slug="early-bird",
            origin=Badge.Origin.ADMIN,
            name="Early bird",
            description="Signed up on launch day.",
            icon="badges.sunrise",
            enabled=False,
        )

        # Everything earned so far, found quietly as the sweep finds it.
        BadgeChecker().sweep()
        for person in (regular, anna, ben):
            badges.award(person, founder, by=staff)

        # Dates: spread over the weeks, and regular.user's in a believable order.
        for award in Award.objects.exclude(user=regular):
            Award.objects.filter(pk=award.pk).update(
                awarded_at=now - timedelta(days=random.randint(1, 85))
            )
        dated = {
            ("founding-member", 1): 80,
            ("first-post", 1): 70,
            ("commenter", 1): 64,
            ("writer", 1): 34,
            ("night-owl", 1): 12,
        }
        for award in Award.objects.filter(user=regular).select_related("badge"):
            days = dated.get((award.badge.slug, award.tier))
            if award.badge.slug == "popular-post":
                days = 60 - award.pk % 7 * 6
            if days:
                Award.objects.filter(pk=award.pk).update(
                    awarded_at=now - timedelta(days=days)
                )

        # The newest tier earned as it would be: announced, so it is in the
        # notifications and the activity.
        Award.objects.filter(user=regular, badge__slug="commenter", tier=2).delete()
        badges.check(regular, ["commenter"])

        Award.objects.filter(
            user=regular, badge__slug__in=["founding-member", "commenter"]
        ).update(featured=True)
        Award.objects.filter(user=regular, badge__slug="writer").update(hidden=True)

        self.stdout.write(
            self.style.SUCCESS(
                f"{Post.objects.count()} posts, {Comment.objects.count()} comments, "
                f"{Award.objects.count()} awards. regular.user has badges in every state; "
                "regular.user2 has none. staff.user can award badges in the admin."
            )
        )
