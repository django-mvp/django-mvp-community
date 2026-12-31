"""The demo's user model, and the posts and comments its badges measure."""

from django.conf import settings
from django.contrib.auth.models import AbstractUser
from django.db import models
from django.utils import timezone
from mvp.models import PreferencesMixin


class User(PreferencesMixin, AbstractUser):
    """A demo account: Django's user plus the preferences django-mvp stores on it."""

    class Meta(AbstractUser.Meta):
        verbose_name = "user"
        verbose_name_plural = "users"
        swappable = "AUTH_USER_MODEL"


class Post(models.Model):
    """Something a person wrote, so the demo's badges have something to count."""

    author = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="posts",
        verbose_name="author",
        help_text="Who wrote it.",
    )
    title = models.CharField("title", max_length=120, help_text="The post's title.")
    body = models.TextField("body", blank=True, help_text="What the post says.")
    created = models.DateTimeField(
        "written", default=timezone.now, help_text="When it was written."
    )

    class Meta:
        verbose_name = "post"
        verbose_name_plural = "posts"
        ordering = ["-created"]

    def __str__(self):
        """Return the title."""
        return self.title


class Comment(models.Model):
    """A comment on a post."""

    post = models.ForeignKey(
        Post,
        on_delete=models.CASCADE,
        related_name="comments",
        verbose_name="post",
        help_text="The post commented on.",
    )
    author = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="comments",
        verbose_name="author",
        help_text="Who wrote it.",
    )
    body = models.TextField("body", blank=True, help_text="What the comment says.")
    created = models.DateTimeField(
        "written", default=timezone.now, help_text="When it was written."
    )

    class Meta:
        verbose_name = "comment"
        verbose_name_plural = "comments"
        ordering = ["created"]

    def __str__(self):
        """Return who commented on what."""
        return f"{self.author} on {self.post}"
