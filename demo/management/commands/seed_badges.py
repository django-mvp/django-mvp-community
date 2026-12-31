"""Management command that gives the demo posts, comments and badges in every state."""

# ruff: noqa: S311 (random numbers here make demo data, never secrets)

import random
from datetime import timedelta

from django.conf import settings
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Permission
from django.core.management import call_command
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone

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

    help = (
        "Create posts, comments and badges in every state: regular.user has "
        "badges at several tiers, regular.user2 has none, staff.user can "
        "manage badges in the admin."
    )

    def handle(self, *args, **options):
        """Refuse unless DEBUG is on, then rebuild everything in one transaction."""
        if not settings.DEBUG:
            raise CommandError("seed_badges only runs with DEBUG on.")
        call_command("seed_demo", verbosity=0)
        call_command("seed_activity", verbosity=0)
        # One transaction: SQLite waits for the disk after every commit, and
        # the announcements of new awards then go out once, at the end.
        with transaction.atomic():
            self.rebuild()

    def rebuild(self):
        """Create the people, posts, comments, badges and awards."""
        self.random = random.Random(31)
        self.now = timezone.now()
        self.people()
        Award.objects.all().delete()
        Progress.objects.all().delete()
        Badge.objects.all().delete()
        Comment.objects.all().delete()
        Post.objects.all().delete()
        self.write_posts()
        self.write_comments()
        self.make_badges()
        self.date_awards()
        self.stdout.write(
            self.style.SUCCESS(
                f"{Post.objects.count()} posts, {Comment.objects.count()} comments, "
                f"{Award.objects.count()} awards. regular.user has badges in every "
                "state, regular.user2 has none, staff.user can manage badges in the "
                "admin."
            )
        )

    def people(self):
        """Find the three accounts, make the second person, and let staff manage badges."""
        users = get_user_model()
        field = users.USERNAME_FIELD
        self.regular = users.objects.get(email="regular.user@example.com")
        self.staff = users.objects.get(email="staff.user@example.com")
        self.anna = users.objects.get(email="anna@example.com")
        self.ben = users.objects.get(email="ben@example.com")
        self.second, _ = users.objects.get_or_create(
            **{field: "regular.user2@example.com"},
            defaults={"email": "regular.user2@example.com"},
        )
        self.second.set_password("password")
        for person, first, last in (
            (self.regular, "Regular", "User"),
            (self.second, "Second", "User"),
            (self.staff, "Staff", "User"),
        ):
            person.first_name, person.last_name = first, last
            person.save()
        self.staff.user_permissions.add(
            *Permission.objects.filter(content_type__app_label="mvp_community_badges"),
            *Permission.objects.filter(codename="view_user"),
        )
        self.others = list(
            users.objects.exclude(
                pk__in=[self.regular.pk, self.second.pk, self.staff.pk]
            )
            .exclude(email="super.user@example.com")
            .order_by("pk")
        )

    def post(self, author, days_ago, hour=None):
        """Make an unsaved post written some days ago.

        Args:
            author: The person who wrote it.
            days_ago: How many days before now.
            hour: The hour it was written at, in the site's time. None picks a
                daytime hour, so only a post given an hour counts as written at night.

        Returns:
            The unsaved ``Post``.
        """
        moment = timezone.localtime(self.now - timedelta(days=days_ago))
        hour = self.random.randint(8, 21) if hour is None else hour
        moment = moment.replace(hour=hour, minute=self.random.randint(0, 59))
        return Post(author=author, title=self.random.choice(TITLES), created=moment)

    def write_posts(self):
        """Give regular.user a hundred posts, one at night, and others a few."""
        posts = [self.post(self.regular, 150 - n) for n in range(99)]
        posts.append(self.post(self.regular, 12, hour=1))
        posts += [self.post(self.anna, 90 - n * 3) for n in range(30)]
        posts += [self.post(self.ben, 60 - n * 8) for n in range(6)]
        for person in self.others[2:12]:
            posts += [
                self.post(person, self.random.randint(1, 80))
                for _ in range(self.random.randint(1, 3))
            ]
        Post.objects.bulk_create(posts)

    def comment(self, author, post, days_after=1):
        """Make an unsaved comment, written some days after its post.

        Args:
            author: Who wrote it.
            post: The post commented on.
            days_after: How many days after the post, never later than now.

        Returns:
            The unsaved ``Comment``.
        """
        created = min(post.created + timedelta(days=days_after), self.now)
        return Comment(author=author, post=post, created=created)

    def write_comments(self):
        """Make three of regular.user's posts popular, and spread the rest."""
        mine = list(Post.objects.filter(author=self.regular).order_by("created"))
        theirs = list(Post.objects.exclude(author=self.regular).order_by("pk"))
        comments = []
        # The same six people on each, so only six different people have commented.
        for post in mine[:3]:
            comments += [self.comment(person, post) for person in self.others[:6]]
        comments += [
            self.comment(self.regular, theirs[n % len(theirs)], days_after=n % 5)
            for n in range(23)
        ]
        comments += [
            self.comment(self.anna, theirs[n * 7 % len(theirs)]) for n in range(60)
        ]
        comments += [
            self.comment(self.ben, theirs[n * 5 % len(theirs)]) for n in range(12)
        ]
        for person in self.others[2:]:
            comments += [
                self.comment(person, self.random.choice(theirs))
                for _ in range(self.random.randint(0, 4))
            ]
        Comment.objects.bulk_create(comments)

    def make_badges(self):
        """Make the badges staff created, find what everyone earned, and award by hand."""
        founder = Badge.objects.create(
            slug="founding-member",
            origin=Badge.Origin.ADMIN,
            name="Founding member",
            description="Joined while the site was new.",
            icon="badges.featured",
        )
        Badge.objects.create(
            slug="bug-hunter",
            origin=Badge.Origin.ADMIN,
            name="Bug hunter",
            description="Reported a bug that got fixed.",
            icon="badges.earned",
        )
        Badge.objects.create(
            slug="early-bird",
            origin=Badge.Origin.ADMIN,
            name="Early bird",
            description="Signed up on launch day.",
            icon="badges.night",
            enabled=False,
        )
        # What everyone has earned so far is found the way the sweep finds it.
        BadgeChecker().sweep()
        for person in (self.regular, self.anna, self.ben):
            badges.award(person, founder, by=self.staff)
        mine = Award.objects.filter(user=self.regular)
        mine.filter(badge__slug__in=["founding-member", "commenter"]).update(
            featured=True
        )
        mine.filter(badge__slug="writer").update(hidden=True)

    def date_awards(self):
        """Spread the awards over the weeks, regular.user's in a believable order."""
        for award in Award.objects.exclude(user=self.regular):
            Award.objects.filter(pk=award.pk).update(
                awarded_at=self.now - timedelta(days=self.random.randint(1, 85))
            )
        dated = {
            ("founding-member", 1): 80,
            ("writer", 1): 140,
            ("writer", 2): 130,
            ("writer", 3): 50,
            ("commenter", 1): 64,
            ("commenter", 2): 20,
            ("night-owl", 1): 12,
        }
        mine = Award.objects.filter(user=self.regular).select_related("badge")
        for award in mine:
            days = dated.get((award.badge.slug, award.tier))
            if award.badge.slug == "popular-post":
                days = 60 - award.pk % 7 * 6
            Award.objects.filter(pk=award.pk).update(
                awarded_at=self.now - timedelta(days=days)
            )
