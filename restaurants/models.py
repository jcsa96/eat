from decimal import Decimal

from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.urls import reverse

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
