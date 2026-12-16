import re

from django import forms

from datetime import timedelta

from django.utils import timezone

from . import maps
from .models import Cuisine, Invite, Recommendation, Restaurant


class StarRatingWidget(forms.NumberInput):
    """A number box (0-5, one decimal) with a clickable half-star picker next to it."""

    template_name = "restaurants/widgets/stars.html"

    def __init__(self, attrs=None):
        super().__init__({"min": "0", "max": "5", "step": "0.1", "inputmode": "decimal", **(attrs or {})})


class RestaurantForm(forms.ModelForm):
    # Typed as a comma-separated list, so new cuisines can be added on the fly.
    cuisine_names = forms.CharField(
        label="Cuisines",
        max_length=500,
        required=False,
        help_text="Separate with commas, e.g. American, BBQ",
        widget=forms.TextInput(attrs={"autocomplete": "off", "placeholder": "e.g. American, BBQ"}),
    )

    class Meta:
        model = Restaurant
        fields = [
            "google_maps_url",
            "name",
            "cuisine_names",
            "price_range",
            "address",
            "city",
            "latitude",
            "longitude",
            "recommended_by",
            "tried",
            "overall_rating",
            "quality_rating",
            "price_rating",
            "service_rating",
            "notes",
        ]
        widgets = {
            "google_maps_url": forms.URLInput(attrs={"placeholder": "https://maps.app.goo.gl/…"}),
            "latitude": forms.NumberInput(attrs={"step": "any"}),
            "longitude": forms.NumberInput(attrs={"step": "any"}),
            "notes": forms.Textarea(attrs={"rows": 5}),
            "overall_rating": StarRatingWidget,
            "quality_rating": StarRatingWidget,
            "price_rating": StarRatingWidget,
            "service_rating": StarRatingWidget,
        }
        labels = {
            "overall_rating": "Overall",
            "quality_rating": "Quality",
            "price_rating": "Value for money",
            "service_rating": "Service",
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if self.instance.pk:
            self.initial.setdefault("cuisine_names", ", ".join(self.instance.cuisine_names))

    def clean_cuisine_names(self):
        names = []
        for part in re.split(r"[,;/]", self.cleaned_data["cuisine_names"]):
            name = " ".join(part.split())
            if not name:
                continue
            if len(name) > 60:
                raise forms.ValidationError(f"“{name[:20]}…” is too long; keep each cuisine under 60 characters.")
            if name.casefold() not in {n.casefold() for n in names}:
                names.append(name)
        return names

    def save(self, commit=True):
        restaurant = super().save(commit=commit)

        def save_cuisines():
            cuisines = []
            for name in self.cleaned_data.get("cuisine_names", []):
                cuisine = Cuisine.objects.filter(name__iexact=name).first()
                cuisines.append(cuisine or Cuisine.objects.create(name=name))
            restaurant.cuisines.set(cuisines)

        if commit:
            save_cuisines()
        else:
            previous = self.save_m2m

            def save_m2m():
                previous()
                save_cuisines()

            self.save_m2m = save_m2m
        return restaurant


class ImportForm(forms.Form):
    text = forms.CharField(
        label="Paste messages or links",
        widget=forms.Textarea(attrs={"rows": 10, "placeholder": "Paste a WhatsApp chat, or one link per line"}),
    )
    recommended_by = forms.CharField(
        label="Recommended by (optional, applies to all)", max_length=100, required=False
    )


class InviteForm(forms.ModelForm):
    EXPIRY_CHOICES = [("", "Never"), ("7", "In 1 week"), ("30", "In 1 month"), ("90", "In 3 months"), ("365", "In 1 year")]

    expires_in = forms.ChoiceField(label="Link stops working", choices=EXPIRY_CHOICES, required=False)

    class Meta:
        model = Invite
        fields = ["name", "max_devices"]
        labels = {"name": "Who it's for", "max_devices": "Devices"}
        widgets = {"name": forms.TextInput(attrs={"placeholder": "e.g. Ana"})}

    def save(self, commit=True):
        days = self.cleaned_data.get("expires_in")
        self.instance.expires_at = timezone.now() + timedelta(days=int(days)) if days else None
        return super().save(commit=commit)


class RecommendationForm(forms.ModelForm):
    class Meta:
        model = Recommendation
        fields = ["google_maps_url", "comment"]
        labels = {"google_maps_url": "Google Maps link", "comment": "Why do you like it?"}
        widgets = {
            "google_maps_url": forms.URLInput(attrs={"placeholder": "https://maps.app.goo.gl/…"}),
            "comment": forms.Textarea(
                attrs={"rows": 3, "maxlength": 1000, "placeholder": "The croquetas. Trust me on the croquetas."}
            ),
        }

    def clean_google_maps_url(self):
        url = self.cleaned_data["google_maps_url"].strip()
        if not maps.is_maps_link(url):
            raise forms.ValidationError("Paste a Google Maps link: open the place in Google Maps and tap Share.")
        return url
