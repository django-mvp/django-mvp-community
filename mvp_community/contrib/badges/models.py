"""Badges, the awards people earn, and how far each person is towards the next tier."""

from __future__ import annotations

from django.conf import settings
from django.contrib.contenttypes.fields import GenericForeignKey
from django.contrib.contenttypes.models import ContentType
from django.db import IntegrityError, models, transaction
from django.db.models import Count, F, Q
from django.utils import timezone
from django.utils.translation import gettext_lazy as _

from .definitions import BadgeDefinition, Tier, TierInfo, tier_infos
from .registry import registry
from .signals import badge_awarded, badge_revoked


class Badge(models.Model):
    """Something people can earn: defined in code, or created by staff in the admin."""

    class Origin(models.TextChoices):
        """Where a badge is defined."""

        CODE = "code", _("Defined in code")
        ADMIN = "admin", _("Created in the admin")

    # Unique: every lookup from code goes through the slug.
    slug = models.SlugField(
        _("slug"),
        unique=True,
        help_text=_("Ties a badge defined in code to this row. Never changes."),
    )
    # No index: only the admin filters on it.
    origin = models.CharField(
        _("origin"),
        max_length=8,
        choices=Origin.choices,
        default=Origin.ADMIN,
        help_text=_(
            "Where the badge is defined. A badge created in the admin is awarded "
            "by hand."
        ),
    )
    name = models.CharField(
        _("name"),
        max_length=100,
        blank=True,
        help_text=_(
            "The badge's name. A badge defined in code takes its name from the code."
        ),
    )
    description = models.CharField(
        _("description"),
        max_length=200,
        blank=True,
        help_text=_("What it takes to earn the badge, in a sentence."),
    )
    icon = models.CharField(
        _("icon"),
        max_length=60,
        blank=True,
        help_text=_("The name of an icon registered with the site's icon settings."),
    )
    # Indexed: every page lists enabled badges only.
    enabled = models.BooleanField(
        _("enabled"),
        default=True,
        db_index=True,
        help_text=_("Off hides the badge everywhere and stops it being awarded."),
    )
    secret = models.BooleanField(
        _("secret"),
        default=False,
        help_text=_(
            "Hides the name and description from anyone who has not earned it. "
            "Earlier activity entries that name the badge stay as they are."
        ),
    )
    # Not indexed: a site has tens of badges, so sorting them by this costs nothing.
    award_count = models.PositiveIntegerField(
        _("people who earned it"),
        default=0,
        editable=False,
        help_text=_("How many people hold an award of this badge. Kept by the app."),
    )
    created = models.DateTimeField(
        _("created"),
        auto_now_add=True,
        help_text=_("When the badge was first stored."),
    )

    class Meta:
        verbose_name = _("badge")
        verbose_name_plural = _("badges")
        ordering = ["name", "slug"]

    def __str__(self):
        """Return the badge's name."""
        return str(self.display_name)

    @property
    def definition(self) -> BadgeDefinition | None:
        """Return the badge's definition in code, or None for a badge from the admin."""
        if self.origin != self.Origin.CODE:
            return None
        return registry.get(self.slug)

    @property
    def display_name(self):
        """Return the name from the code, or from the row."""
        definition = self.definition
        return (definition.name if definition else "") or self.name or self.slug

    @property
    def display_description(self):
        """Return the description from the code, or from the row."""
        definition = self.definition
        return (definition.description if definition else "") or self.description

    @property
    def display_icon(self):
        """Return the icon's name from the code, or from the row."""
        definition = self.definition
        return (definition.icon if definition else "") or self.icon or "badges"

    @property
    def tiers(self) -> list[TierInfo]:
        """Return the badge's tiers, lowest first. A badge from the admin has one."""
        definition = self.definition
        if definition:
            return definition.get_tiers()
        return tier_infos([Tier(threshold=1)])

    def tier(self, number: int) -> TierInfo | None:
        """Return one tier by its position.

        Args:
            number: The tier's position, counting from 1.

        Returns:
            The tier, or None when the badge has no such tier.
        """
        tiers = self.tiers
        return tiers[number - 1] if 0 < number <= len(tiers) else None

    @property
    def per_object(self) -> bool:
        """Whether the badge is earned once per object, such as once per post."""
        definition = self.definition
        return bool(definition and definition.per_object)

    def recount(self) -> None:
        """Store how many people hold an award of this badge."""
        held = self.awards.aggregate(people=Count("user", distinct=True))["people"]
        Badge.objects.filter(pk=self.pk).update(award_count=held)
        self.award_count = held


class AwardQuerySet(models.QuerySet):
    """Awards, with the ways to give and take them."""

    def shown(self):
        """Return the awards of enabled badges that the person has not hidden.

        Returns:
            The awards a page may show.
        """
        return self.filter(badge__enabled=True, hidden=False)

    def grant(self, user, badge, tier=1, obj=None, by=None, backfill=False):
        """Give a person one tier of a badge, unless they hold it already.

        A database constraint makes a second copy impossible, so two checks
        running at once give one award, not two. A new tier takes the featured
        and hidden choices the person made for the badge's earlier tiers. The
        badge's count of people moves only on the person's first award of it, even
        when two first awards are made at the same moment.

        Args:
            user: The person.
            badge: The ``Badge``.
            tier: The tier's position, counting from 1.
            obj: What the award is for, for a badge earned once per object.
            by: The staff member awarding it by hand.
            backfill: True when the sweep found it, rather than earned just now.

        Returns:
            The new ``Award``, or None when the person already held it.
        """
        earlier = self.filter(user=user, badge=badge).order_by("-tier").first()
        fields = {
            "user": user,
            "badge": badge,
            "tier": tier,
            "awarded_by": by,
            "by_hand": by is not None,
            "featured": bool(earlier and earlier.featured),
            "hidden": bool(earlier and earlier.hidden),
        }
        if obj is not None:
            fields["content_type"] = ContentType.objects.get_for_model(obj)
            fields["object_id"] = str(obj.pk)
        try:
            with transaction.atomic():
                award = self.create(**fields)
                # Counted after the create, not read before it, so another grant
                # that made the person's first award in between is not counted twice.
                if self.filter(user=user, badge=badge).count() == 1:
                    Badge.objects.filter(pk=badge.pk).update(
                        award_count=F("award_count") + 1
                    )
        except IntegrityError:
            return None
        transaction.on_commit(
            lambda: badge_awarded.send(sender=Award, award=award, backfill=backfill)
        )
        return award

    def revoke(self):
        """Delete these awards, say so for each, and recount the badges they were of.

        Returns:
            How many awards were taken back.
        """
        awards = list(self.select_related("badge", "user"))
        if not awards:
            return 0
        self.model._default_manager.filter(pk__in=[a.pk for a in awards]).delete()
        for award in awards:
            badge_revoked.send(sender=Award, award=award)
        for badge in {award.badge.pk: award.badge for award in awards}.values():
            badge.recount()
        return len(awards)


class Award(models.Model):
    """One person earning one tier of a badge, or one tier for one object."""

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="badge_awards",
        verbose_name=_("person"),
        help_text=_("The person who earned it."),
    )
    badge = models.ForeignKey(
        Badge,
        on_delete=models.CASCADE,
        related_name="awards",
        verbose_name=_("badge"),
        help_text=_("The badge earned."),
    )
    tier = models.PositiveSmallIntegerField(
        _("tier"),
        default=1,
        help_text=_("Which of the badge's tiers, counting from 1 for the lowest."),
    )
    content_type = models.ForeignKey(
        ContentType,
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        verbose_name=_("earned for (type)"),
        help_text=_(
            "The kind of thing it was earned for, when the badge is earned once "
            "per object."
        ),
    )
    # Text, so an object keyed by a UUID matches as well as one keyed by a number.
    object_id = models.CharField(
        _("earned for (id)"),
        max_length=64,
        null=True,
        blank=True,
        help_text=_(
            "The thing it was earned for, when the badge is earned once per object."
        ),
    )
    earned_for = GenericForeignKey("content_type", "object_id")
    # Indexed: the newest awards are listed first.
    awarded_at = models.DateTimeField(
        _("awarded"),
        default=timezone.now,
        db_index=True,
        help_text=_("When it was earned."),
    )
    awarded_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="+",
        verbose_name=_("awarded by"),
        help_text=_("Who awarded it by hand. Empty when it was earned."),
    )
    by_hand = models.BooleanField(
        _("awarded by hand"),
        default=False,
        help_text=_(
            "Set when a person awarded it, not a check. A check never takes it "
            "back, even after the person who awarded it is deleted."
        ),
    )
    featured = models.BooleanField(
        _("featured"),
        default=False,
        help_text=_("Shown on the person's profile."),
    )
    hidden = models.BooleanField(
        _("hidden"),
        default=False,
        help_text=_("Kept off the person's profile."),
    )

    objects = AwardQuerySet.as_manager()

    class Meta:
        verbose_name = _("award")
        verbose_name_plural = _("awards")
        ordering = ["-awarded_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["user", "badge", "tier"],
                condition=Q(object_id__isnull=True),
                name="badges_award_once_per_tier",
            ),
            models.UniqueConstraint(
                fields=["user", "badge", "tier", "content_type", "object_id"],
                condition=Q(object_id__isnull=False),
                name="badges_award_once_per_object",
            ),
        ]
        indexes = [
            # A profile lists a person's featured awards.
            models.Index(fields=["user", "featured"], name="badges_award_featured"),
        ]

    def __str__(self):
        """Return the person, the badge and the tier."""
        tier = self.tier_info
        label = f"{self.badge}" if not tier or tier.only else f"{self.badge} ({tier})"
        return f"{self.user}: {label}"

    @property
    def tier_info(self) -> TierInfo | None:
        """Return the award's tier, named and coloured."""
        return self.badge.tier(self.tier)


class Progress(models.Model):
    """How far one person is towards the next tier of one badge."""

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="badge_progress",
        verbose_name=_("person"),
        help_text=_("The person measured."),
    )
    badge = models.ForeignKey(
        Badge,
        on_delete=models.CASCADE,
        related_name="progress",
        verbose_name=_("badge"),
        help_text=_("The badge measured."),
    )
    value = models.PositiveBigIntegerField(
        _("value"),
        default=0,
        help_text=_("The number the badge measured, such as posts written."),
    )
    updated = models.DateTimeField(
        _("updated"),
        auto_now=True,
        help_text=_("When it was last measured."),
    )

    class Meta:
        verbose_name = _("progress")
        verbose_name_plural = _("progress")
        constraints = [
            models.UniqueConstraint(
                fields=["user", "badge"], name="badges_progress_once"
            )
        ]

    def __str__(self):
        """Return the person, the badge and the value."""
        return f"{self.user}: {self.badge} {self.value}"
