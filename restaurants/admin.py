from django.contrib import admin

from .models import Cuisine, Restaurant


@admin.register(Cuisine)
class CuisineAdmin(admin.ModelAdmin):
    search_fields = ["name"]


@admin.register(Restaurant)
class RestaurantAdmin(admin.ModelAdmin):
    list_display = ["name", "city", "cuisine", "price_range", "tried", "overall_rating", "recommended_by"]
    list_filter = ["tried", "city", "cuisine", "price_range"]
    search_fields = ["name", "address", "city", "notes", "recommended_by"]
    autocomplete_fields = ["cuisine"]
    readonly_fields = ["overall_rating", "created_at", "updated_at"]
    fieldsets = [
        (None, {"fields": ["name", "cuisine", "price_range", "recommended_by"]}),
        ("Location", {"fields": ["google_maps_url", "address", "city", "latitude", "longitude"]}),
        ("Ratings", {"fields": ["tried", "quality_rating", "price_rating", "service_rating", "overall_rating"]}),
        ("Notes", {"fields": ["notes"]}),
        ("History", {"fields": ["created_at", "updated_at"], "classes": ["collapse"]}),
    ]
