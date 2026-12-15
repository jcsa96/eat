from django.contrib import admin

from .models import Cuisine, Invite, Restaurant


@admin.register(Cuisine)
class CuisineAdmin(admin.ModelAdmin):
    search_fields = ["name"]


@admin.register(Restaurant)
class RestaurantAdmin(admin.ModelAdmin):
    list_display = ["name", "city", "cuisine_list", "price_range", "tried", "overall_rating", "recommended_by"]
    list_filter = ["tried", "city", "cuisines", "price_range"]
    search_fields = ["name", "address", "city", "notes", "recommended_by"]
    autocomplete_fields = ["cuisines"]
    readonly_fields = ["created_at", "updated_at"]
    fieldsets = [
        (None, {"fields": ["name", "cuisines", "price_range", "recommended_by"]}),
        ("Location", {"fields": ["google_maps_url", "address", "city", "latitude", "longitude"]}),
        ("Ratings", {"fields": ["tried", "overall_rating", "quality_rating", "price_rating", "service_rating"]}),
        ("Notes", {"fields": ["notes"]}),
        ("History", {"fields": ["created_at", "updated_at"], "classes": ["collapse"]}),
    ]

    def get_queryset(self, request):
        return super().get_queryset(request).prefetch_related("cuisines")

    @admin.display(description="Cuisines")
    def cuisine_list(self, obj):
        return ", ".join(obj.cuisine_names)


@admin.register(Invite)
class InviteAdmin(admin.ModelAdmin):
    list_display = ["name", "devices_used", "max_devices", "expires_at", "revoked", "last_used_at"]
    readonly_fields = ["token", "devices_used", "last_used_at", "created_at"]
