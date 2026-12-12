"""The demo's user model."""

from django.contrib.auth.models import AbstractUser
from django.db import models
from mvp.models import PreferencesMixin


class User(PreferencesMixin, AbstractUser):
    """A demo account: Django's user plus the preferences django-mvp stores on it."""

    class Meta(AbstractUser.Meta):
        verbose_name = "user"
        verbose_name_plural = "users"
        swappable = "AUTH_USER_MODEL"


class PracticeDay(models.Model):
    """A day a person practised: what the practice reminder checks before nudging."""

    user = models.ForeignKey("demo.User", on_delete=models.CASCADE, related_name="practice_days")
    day = models.DateField()

    class Meta:
        unique_together = [("user", "day")]
        ordering = ["-day"]
