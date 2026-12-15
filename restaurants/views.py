from django.contrib import messages
from django.contrib.auth.decorators import user_passes_test
from django.http import HttpResponse, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_GET, require_POST

from . import maps
from .forms import ImportForm, RestaurantForm
from .models import Cuisine, Restaurant

staff_required = user_passes_test(lambda user: user.is_active and user.is_staff)


# --------------------------------------------------------------------------
# Public
# --------------------------------------------------------------------------


def healthz(request):
    """Used by Docker to check the app is up. Touches the database too."""
    Restaurant.objects.exists()
    return HttpResponse("ok", content_type="text/plain")


def _public_data(restaurant):
    """What the public page needs about one restaurant, as plain JSON values."""

    def number(value):
        return float(value) if value is not None else None

    return {
        "id": restaurant.pk,
        "name": restaurant.name,
        "cuisines": restaurant.cuisine_names,
        "price": restaurant.get_price_range_display() if restaurant.price_range else "",
        "priceLevel": int(restaurant.price_range) if restaurant.price_range else None,
        "address": restaurant.address,
        "city": restaurant.city,
        "lat": number(restaurant.latitude),
        "lng": number(restaurant.longitude),
        "mapsUrl": restaurant.google_maps_url,
        "tried": restaurant.tried,
        "overall": number(restaurant.overall_rating),
        "quality": number(restaurant.quality_rating),
        "value": number(restaurant.price_rating),
        "service": number(restaurant.service_rating),
        "notes": restaurant.notes,
        "recommendedBy": restaurant.recommended_by,
    }


def home(request):
    restaurants = Restaurant.objects.prefetch_related("cuisines").order_by("name")
    data = [_public_data(r) for r in restaurants]
    cities = sorted({r["city"] for r in data if r["city"]}, key=str.casefold)
    cuisines = sorted({name for r in data for name in r["cuisines"]}, key=str.casefold)
    return render(
        request,
        "restaurants/home.html",
        {
            "restaurants_data": data,
            "cities": cities,
            "cuisines": cuisines,
            "price_choices": Restaurant.PriceRange.choices,
            "count": len(data),
        },
    )


# --------------------------------------------------------------------------
# Owner area (login required)
# --------------------------------------------------------------------------


@staff_required
def manage_list(request):
    restaurants = Restaurant.objects.prefetch_related("cuisines")
    status = request.GET.get("status")
    if status == "to-try":
        restaurants = restaurants.filter(tried=False)
    elif status == "tried":
        restaurants = restaurants.filter(tried=True)
    return render(
        request,
        "restaurants/manage/list.html",
        {"restaurants": restaurants.order_by("-updated_at"), "status": status},
    )


def _edit(request, restaurant, template_title):
    # /manage/add/?url=… pre-fills the link (used when an import couldn't read it).
    initial = {"google_maps_url": request.GET["url"]} if not restaurant.pk and request.GET.get("url") else None
    form = RestaurantForm(request.POST or None, instance=restaurant, initial=initial)
    if request.method == "POST" and form.is_valid():
        saved = form.save()
        messages.success(request, f"Saved {saved.name}.")
        if "save_and_add" in request.POST:
            return redirect("manage:add")
        return redirect("manage:list")
    return render(
        request,
        "restaurants/manage/form.html",
        {
            "form": form,
            "restaurant": restaurant,
            "title": template_title,
            "cuisines": Cuisine.objects.values_list("name", flat=True),
        },
    )


@staff_required
def manage_add(request):
    return _edit(request, Restaurant(), "Add a restaurant")


@staff_required
def manage_rate(request, pk):
    restaurant = get_object_or_404(Restaurant, pk=pk)
    return _edit(request, restaurant, restaurant.name)


@staff_required
def manage_delete(request, pk):
    restaurant = get_object_or_404(Restaurant, pk=pk)
    if request.method == "POST":
        restaurant.delete()
        messages.success(request, f"Deleted {restaurant.name}.")
        return redirect("manage:list")
    return render(request, "restaurants/manage/delete.html", {"restaurant": restaurant})


@staff_required
@require_GET
def manage_lookup(request):
    """JSON: read name, address, city and coordinates from a Google Maps link."""
    try:
        info = maps.lookup_place(request.GET.get("url", ""))
    except maps.MapsLookupError as exc:
        return JsonResponse({"ok": False, "error": str(exc)}, status=400)
    return JsonResponse({"ok": True, "place": info.as_json()})


@staff_required
def manage_import(request):
    """Step 1 of the bulk import: find the links in pasted text and show them."""
    form = ImportForm(request.POST or None)
    links = []
    if request.method == "POST" and form.is_valid():
        existing = set(Restaurant.objects.exclude(google_maps_url="").values_list("google_maps_url", flat=True))
        links = [{"url": url, "exists": url in existing} for url in maps.find_maps_links(form.cleaned_data["text"])]
        if not links:
            messages.warning(request, "No Google Maps links found in that text.")
    return render(request, "restaurants/manage/import.html", {"form": form, "links": links})


@staff_required
@require_POST
def manage_import_one(request):
    """Step 2 of the bulk import, called once per link by the page's script."""
    url = request.POST.get("url", "").strip()
    recommended_by = request.POST.get("recommended_by", "").strip()[:100]

    if Restaurant.objects.filter(google_maps_url=url).exists():
        return JsonResponse({"ok": True, "status": "skipped", "message": "Already in your list."})
    try:
        info = maps.lookup_place(url)
    except maps.MapsLookupError as exc:
        return JsonResponse({"ok": False, "status": "failed", "message": str(exc)})

    duplicate = Restaurant.objects.filter(name__iexact=info.name, city__iexact=info.city).first() if info.name else None
    if duplicate:
        return JsonResponse(
            {"ok": True, "status": "skipped", "message": f"Already in your list as {duplicate}.", "id": duplicate.pk}
        )

    restaurant = Restaurant.objects.create(
        name=info.name or "Unnamed place",
        address=info.address,
        city=info.city,
        latitude=info.latitude,
        longitude=info.longitude,
        google_maps_url=url,
        recommended_by=recommended_by,
        tried=False,
    )
    return JsonResponse(
        {"ok": True, "status": "created", "message": str(restaurant), "id": restaurant.pk}
    )
