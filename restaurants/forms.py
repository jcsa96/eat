from django import forms

from .models import Cuisine, Restaurant

STAR_CHOICES = [("", "Not rated")] + [(n, "★" * n) for n in range(1, 6)]


class StarRatingWidget(forms.RadioSelect):
    template_name = "restaurants/widgets/stars.html"


class StarRatingField(forms.TypedChoiceField):
    def __init__(self, **kwargs):
        super().__init__(
            choices=STAR_CHOICES,
            coerce=int,
            empty_value=None,
            required=False,
            widget=StarRatingWidget,
            **kwargs,
        )


class RestaurantForm(forms.ModelForm):
    # Typed as free text with suggestions, so a new cuisine can be added on the fly.
    cuisine_name = forms.CharField(
        label="Cuisine",
        max_length=60,
        required=False,
        widget=forms.TextInput(attrs={"list": "cuisine-options", "autocomplete": "off"}),
    )
    quality_rating = StarRatingField(label="Quality")
    price_rating = StarRatingField(label="Value for money")
    service_rating = StarRatingField(label="Service")

    class Meta:
        model = Restaurant
        fields = [
            "google_maps_url",
            "name",
            "cuisine_name",
            "price_range",
            "address",
            "city",
            "latitude",
            "longitude",
            "recommended_by",
            "tried",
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
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if self.instance.pk and self.instance.cuisine:
            self.initial.setdefault("cuisine_name", self.instance.cuisine.name)

    def clean_cuisine_name(self):
        return " ".join(self.cleaned_data["cuisine_name"].split())

    def save(self, commit=True):
        name = self.cleaned_data.get("cuisine_name")
        if name:
            cuisine = Cuisine.objects.filter(name__iexact=name).first()
            self.instance.cuisine = cuisine or Cuisine.objects.create(name=name)
        else:
            self.instance.cuisine = None
        return super().save(commit=commit)


class ImportForm(forms.Form):
    text = forms.CharField(
        label="Paste messages or links",
        widget=forms.Textarea(attrs={"rows": 10, "placeholder": "Paste a WhatsApp chat, or one link per line"}),
    )
    recommended_by = forms.CharField(
        label="Recommended by (optional, applies to all)", max_length=100, required=False
    )
