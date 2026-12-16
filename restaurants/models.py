import secrets
from decimal import Decimal

from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.urls import reverse
from django.utils import timezone

# Ratings go from 0 to 5 with one decimal, like Google Maps (e.g. 4.3).
RATING_VALIDATORS = [MinValueValidator(Decimal("0")), MaxValueValidator(Decimal("5"))]


def rating_field(verbose_name=None):
    return models.DecimalField(
        verbose_name, max_digits=2, decimal_places=1, null=True, blank=True, validators=RATING_VALIDATORS
    )


class Cuisine(models.Model):
    name = models.CharField(max_length=60, unique=True)

    class Meta:
        ordering = ["name"]

    def __str__(self):
        return self.name


class Restaurant(models.Model):
    class PriceRange(models.TextChoices):
        CHEAP = "1", "€"
        MODERATE = "2", "€€"
        EXPENSIVE = "3", "€€€"
        LUXURY = "4", "€€€€"

    name = models.CharField(max_length=200)
    # Works like tags: a place can be both "American" and "BBQ", and the public
    # filter for either one shows it.
    cuisines = models.ManyToManyField(Cuisine, blank=True, related_name="restaurants")
    price_range = models.CharField(max_length=1, choices=PriceRange.choices, blank=True)

    # Location
    address = models.CharField(max_length=300, blank=True)
    city = models.CharField(max_length=100, blank=True, db_index=True)
    latitude = models.DecimalField(max_digits=9, decimal_places=6, null=True, blank=True)
    longitude = models.DecimalField(max_digits=9, decimal_places=6, null=True, blank=True)
    google_maps_url = models.URLField("Google Maps URL", max_length=1000, blank=True)

    # Ratings from 0 to 5. The overall rating is set on its own, not calculated.
    tried = models.BooleanField(
        default=False, help_text="Untick for places that are still on the to-try list."
    )
    overall_rating = rating_field()
    quality_rating = rating_field()
    price_rating = rating_field("value for money rating")
    service_rating = rating_field()

    notes = models.TextField(blank=True)
    recommended_by = models.CharField(max_length=100, blank=True)

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["name"]

    def __str__(self):
        return f"{self.name} ({self.city})" if self.city else self.name

    def get_absolute_url(self):
        return reverse("manage:rate", args=[self.pk])

    @property
    def ratings(self):
        return [
            r
            for r in (self.overall_rating, self.quality_rating, self.price_rating, self.service_rating)
            if r is not None
        ]

    def save(self, *args, **kwargs):
        # Any rating means you've been there.
        if self.ratings:
            self.tried = True
            update_fields = kwargs.get("update_fields")
            if update_fields is not None:
                kwargs["update_fields"] = {*update_fields, "tried"}
        super().save(*args, **kwargs)

    @property
    def cuisine_names(self):
        return [c.name for c in self.cuisines.all()]

    @property
    def has_location(self):
        return self.latitude is not None and self.longitude is not None


def _new_invite_token():
    return secrets.token_urlsafe(16)


# Access codes are typed by hand, so leave out letters and digits that look alike (0/O, 1/I/L).
CODE_ALPHABET = "ABCDEFGHJKMNPQRSTUVWXYZ23456789"
CODE_LENGTH = 8


def _new_invite_code():
    return "".join(secrets.choice(CODE_ALPHABET) for _ in range(CODE_LENGTH))


def normalize_code(value):
    """What someone typed, as stored: upper case, without spaces or dashes."""
    return "".join(ch for ch in (value or "").upper() if ch.isalnum())


class Invite(models.Model):
    """A personal link that unlocks the site on a friend's devices."""

    name = models.CharField("who it's for", max_length=100)
    token = models.CharField(max_length=40, unique=True, default=_new_invite_token, editable=False)
    # The same invite as a short code to type on the landing page, for when the link is lost.
    code = models.CharField(max_length=CODE_LENGTH, unique=True, default=_new_invite_code, editable=False)
    max_devices = models.PositiveSmallIntegerField(
        default=3, validators=[MinValueValidator(1), MaxValueValidator(20)],
        help_text="How many phones or computers can open the site with this link.",
    )
    expires_at = models.DateTimeField(null=True, blank=True)
    revoked = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)
    last_used_at = models.DateTimeField(null=True, blank=True, editable=False)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return self.name

    def get_absolute_url(self):
        return reverse("invite", args=[self.token])

    @property
    def display_code(self):
        """The code as people read it: ABCD-EFGH."""
        half = len(self.code) // 2
        return f"{self.code[:half]}-{self.code[half:]}"

    @property
    def is_expired(self):
        return self.expires_at is not None and self.expires_at <= timezone.now()

    @property
    def is_active(self):
        return not self.revoked and not self.is_expired

    @property
    def device_count(self):
        return self.devices.count()

    @property
    def has_free_device(self):
        return self.device_count < self.max_devices


class InviteDevice(models.Model):
    """A phone or computer that was let in with an invite link."""

    invite = models.ForeignKey(Invite, on_delete=models.CASCADE, related_name="devices")
    ip = models.GenericIPAddressField("IP address", null=True, blank=True)
    user_agent = models.CharField(max_length=400, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    last_seen_at = models.DateTimeField(default=timezone.now)

    class Meta:
        ordering = ["created_at"]

    def __str__(self):
        return f"{self.invite.name}: {self.browser}"

    @property
    def browser(self):
        return describe_user_agent(self.user_agent)


def describe_user_agent(ua):
    """A short, human description such as 'iPhone · Safari'."""
    if not ua:
        return "Unknown device"
    low = ua.lower()
    for marker, label in (
        ("whatsapp", "WhatsApp link preview"),
        ("facebookexternalhit", "Facebook/WhatsApp link preview"),
        ("telegrambot", "Telegram link preview"),
        ("slackbot", "Slack link preview"),
        ("twitterbot", "X/Twitter link preview"),
        ("discordbot", "Discord link preview"),
        ("bot", "Bot"),
    ):
        if marker in low:
            return label
    if "iphone" in low:
        device = "iPhone"
    elif "ipad" in low:
        device = "iPad"
    elif "android" in low:
        device = "Android"
    elif "mac os x" in low or "macintosh" in low:
        device = "Mac"
    elif "windows" in low:
        device = "Windows"
    elif "linux" in low:
        device = "Linux"
    else:
        device = ""
    if "edg/" in low:
        browser = "Edge"
    elif "firefox/" in low or "fxios/" in low:
        browser = "Firefox"
    elif "samsungbrowser/" in low:
        browser = "Samsung Internet"
    elif "crios/" in low or "chrome/" in low:
        browser = "Chrome"
    elif "safari/" in low:
        browser = "Safari"
    else:
        browser = ""
    return " · ".join(part for part in (device, browser) if part) or "Unknown device"


class Recommendation(models.Model):
    """A restaurant a friend suggests from the About page. It joins the "to try"
    list only once the owner approves it."""

    class Status(models.TextChoices):
        PENDING = "pending", "Waiting for approval"
        APPROVED = "approved", "Added"
        REJECTED = "rejected", "Declined"

    google_maps_url = models.URLField("Google Maps URL", max_length=1000)
    comment = models.TextField("why they like it", max_length=1000)
    recommended_by = models.CharField(max_length=100)
    invite = models.ForeignKey(
        Invite, on_delete=models.SET_NULL, null=True, blank=True, related_name="recommendations"
    )

    # Read from the link when it's sent, so the owner sees what the place is.
    name = models.CharField(max_length=200, blank=True)
    address = models.CharField(max_length=300, blank=True)
    city = models.CharField(max_length=100, blank=True)
    latitude = models.DecimalField(max_digits=9, decimal_places=6, null=True, blank=True)
    longitude = models.DecimalField(max_digits=9, decimal_places=6, null=True, blank=True)

    status = models.CharField(max_length=10, choices=Status.choices, default=Status.PENDING, db_index=True)
    restaurant = models.ForeignKey(
        Restaurant, on_delete=models.SET_NULL, null=True, blank=True, related_name="recommendations"
    )
    created_at = models.DateTimeField(auto_now_add=True)
    decided_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.name or self.google_maps_url} (from {self.recommended_by})"
