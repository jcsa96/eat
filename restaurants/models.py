from decimal import ROUND_HALF_UP, Decimal

from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.urls import reverse

STAR_VALIDATORS = [MinValueValidator(1), MaxValueValidator(5)]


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

    # Ratings, 1 to 5 stars. Overall is the average of the three and is kept
    # in the database so the public page can filter and sort on it.
    tried = models.BooleanField(
        default=False, help_text="Untick for places that are still on the to-try list."
    )
    quality_rating = models.PositiveSmallIntegerField(null=True, blank=True, validators=STAR_VALIDATORS)
    price_rating = models.PositiveSmallIntegerField(
        "value for money rating", null=True, blank=True, validators=STAR_VALIDATORS
    )
    service_rating = models.PositiveSmallIntegerField(null=True, blank=True, validators=STAR_VALIDATORS)
    overall_rating = models.DecimalField(max_digits=3, decimal_places=2, null=True, blank=True, editable=False)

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
    def individual_ratings(self):
        return [r for r in (self.quality_rating, self.price_rating, self.service_rating) if r is not None]

    def compute_overall_rating(self):
        ratings = self.individual_ratings
        if not ratings:
            return None
        average = Decimal(sum(ratings)) / Decimal(len(ratings))
        return average.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)

    def save(self, *args, **kwargs):
        self.overall_rating = self.compute_overall_rating()
        if self.individual_ratings:
            self.tried = True
        update_fields = kwargs.get("update_fields")
        if update_fields is not None:
            kwargs["update_fields"] = {*update_fields, "overall_rating", "tried"}
        super().save(*args, **kwargs)

    @property
    def cuisine_names(self):
        return [c.name for c in self.cuisines.all()]

    @property
    def has_location(self):
        return self.latitude is not None and self.longitude is not None
