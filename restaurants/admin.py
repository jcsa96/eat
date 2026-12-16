from django.contrib import admin

from .models import Cuisine, Invite, InviteDevice, Recommendation, Restaurant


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


class InviteDeviceInline(admin.TabularInline):
    model = InviteDevice
    extra = 0
    fields = ["browser", "ip", "user_agent", "created_at", "last_seen_at"]
    readonly_fields = fields


@admin.register(Invite)
class InviteAdmin(admin.ModelAdmin):
    list_display = ["name", "device_count", "max_devices", "expires_at", "revoked", "last_used_at"]
    readonly_fields = ["token", "last_used_at", "created_at"]
    inlines = [InviteDeviceInline]


@admin.register(Recommendation)
class RecommendationAdmin(admin.ModelAdmin):
    list_display = ["__str__", "recommended_by", "status", "created_at"]
    list_filter = ["status"]
    search_fields = ["name", "city", "comment", "recommended_by"]
    raw_id_fields = ["invite", "restaurant"]
