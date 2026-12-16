from django.contrib import messages
from django.contrib.auth.decorators import user_passes_test
from django.db.models import Count
from django.utils import timezone
from django.http import HttpResponse, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views.decorators.http import require_GET, require_POST

from . import access, maps
from .forms import ImportForm, InviteForm, RecommendationForm, RestaurantForm
from .models import Cuisine, Invite, InviteDevice, Recommendation, Restaurant, normalize_code

staff_required = user_passes_test(access.is_owner)


# --------------------------------------------------------------------------
# Public
# --------------------------------------------------------------------------


def healthz(request):
    """Used by Docker to check the app is up. Touches the database too."""
    Restaurant.objects.exists()
    return HttpResponse("ok", content_type="text/plain")


def robots_txt(request):
    return HttpResponse("User-agent: *\nDisallow: /\n", content_type="text/plain")


def invite(request, token):
    """A personal invite link. GET shows a button; pressing it (POST) lets this device in.

    Apps like WhatsApp fetch links to build previews. They only ever GET, so
    they never use up one of the invite's devices.
    """
    invite = Invite.objects.filter(token=token).first()
    if invite is None or not invite.is_active:
        return access.private_page(request, "expired")
    device = access.current_device(request)
    if device is not None and device.invite_id == invite.pk:
        return redirect("home")
    if not invite.has_free_device:
        return access.private_page(request, "full")
    if request.method == "POST":
        access.register_device(request, invite)
        return redirect("home")
    return render(request, "restaurants/invite.html")


@require_POST
def enter_code(request):
    """The access-code box on the landing page: the same as opening the invite link."""
    typed = request.POST.get("code", "").strip()[:40]
    if access.too_many_code_tries(request):
        return access.private_page(request, "code-wait", status=429, code=typed)
    code = normalize_code(typed)
    invite = Invite.objects.filter(code=code).first() if code else None
    if invite is None:
        access.count_wrong_code(request)
        return access.private_page(request, "code-wrong", code=typed)
    if not invite.is_active:
        return access.private_page(request, "code-expired", code=typed)
    device = access.current_device(request)
    if device is not None and device.invite_id == invite.pk:
        return redirect("home")
    if not invite.has_free_device:
        return access.private_page(request, "code-full", code=typed)
    access.register_device(request, invite)
    return redirect("home")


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


MAX_PENDING_PER_INVITE = 10


def _find_existing(url, name="", city=""):
    """A restaurant already on the list with this link, or this name in this city."""
    existing = Restaurant.objects.filter(google_maps_url=url).first()
    if existing is None and name:
        existing = Restaurant.objects.filter(name__iexact=name, city__iexact=city).first()
    return existing


def about(request):
    """How the ratings work, and a bit about me."""
    return render(request, "restaurants/about.html")


def recommend(request):
    """Friends suggest a place; it joins the to-try list once the owner approves it."""
    device = access.current_device(request)
    invite = device.invite if device else None
    if invite:
        recommender = invite.name
    else:  # the owner, trying it out
        recommender = request.user.get_short_name() or request.user.get_username()
    mine = Recommendation.objects.filter(invite=invite)[:5] if invite else []

    form = RecommendationForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        url = form.cleaned_data["google_maps_url"]
        if invite and invite.recommendations.filter(status=Recommendation.Status.PENDING).count() >= MAX_PENDING_PER_INVITE:
            form.add_error(None, "You have plenty of suggestions waiting already. Give me a chance to try them first!")
        elif Recommendation.objects.filter(google_maps_url=url, status=Recommendation.Status.PENDING).exists():
            form.add_error("google_maps_url", "Someone already suggested this place. It's waiting for my approval.")
        elif (existing := _find_existing(url)) is not None:
            form.add_error("google_maps_url", f"{existing.name} is already on the list.")
        else:
            rec = form.save(commit=False)
            rec.invite = invite
            rec.recommended_by = recommender[:100]
            # Best effort: read the place now so I can see what it is when approving.
            try:
                info = maps.lookup_place(url)
            except maps.MapsLookupError:
                info = None
            if info is not None:
                existing = _find_existing(url, info.name, info.city)
                if existing is not None:
                    form.add_error("google_maps_url", f"{existing.name} is already on the list.")
                    info = None
                else:
                    rec.name, rec.address, rec.city = info.name[:200], info.address[:300], info.city[:100]
                    rec.latitude, rec.longitude = info.latitude, info.longitude
            if not form.errors:
                rec.save()
                return redirect(f"{reverse('recommend')}?sent=1")

    return render(
        request,
        "restaurants/recommend.html",
        {"form": form, "recommender": recommender, "mine": mine, "sent": request.GET.get("sent") == "1"},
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


# --------------------------------------------------------------------------
# Invites (owner only)
# --------------------------------------------------------------------------


@staff_required
def manage_invites(request):
    form = InviteForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        invite = form.save()
        messages.success(request, f"Invite for {invite.name} created. Copy the link or the access code below and send it to them.")
        return redirect(f"{request.path}#invite-{invite.pk}")
    invites = [
        {"invite": i, "url": request.build_absolute_uri(i.get_absolute_url())}
        for i in Invite.objects.prefetch_related("devices").annotate(num_devices=Count("devices"))
    ]
    return render(request, "restaurants/manage/invites.html", {"form": form, "invites": invites})


@staff_required
@require_POST
def manage_invite_action(request, pk, action):
    invite = get_object_or_404(Invite, pk=pk)
    if action == "cancel":
        invite.revoked = True
        invite.save(update_fields=["revoked"])
        messages.success(request, f"{invite.name}'s link and code no longer work, on any device.")
    elif action == "restore":
        invite.revoked = False
        invite.save(update_fields=["revoked"])
        messages.success(request, f"{invite.name}'s link and code work again.")
    elif action == "delete":
        invite.delete()
        messages.success(request, f"Deleted {invite.name}'s invite.")
    return redirect("manage:invites")


@staff_required
@require_POST
def manage_device_remove(request, pk):
    device = get_object_or_404(InviteDevice.objects.select_related("invite"), pk=pk)
    device.delete()
    messages.success(request, f"Removed {device.browser} from {device.invite.name}'s devices.")
    return redirect(f"{reverse('manage:invites')}#invite-{device.invite_id}")


# --------------------------------------------------------------------------
# Recommendations from friends (owner only)
# --------------------------------------------------------------------------


@staff_required
def manage_suggestions(request):
    pending = Recommendation.objects.filter(status=Recommendation.Status.PENDING).select_related("invite")
    decided = (
        Recommendation.objects.exclude(status=Recommendation.Status.PENDING)
        .select_related("restaurant")
        .order_by("-decided_at")[:20]
    )
    return render(request, "restaurants/manage/suggestions.html", {"pending": pending, "decided": decided})


def _restaurant_from(rec):
    """Add the recommended place to the "to try" list, as if I had added it myself."""
    if not rec.name:
        try:
            info = maps.lookup_place(rec.google_maps_url)
        except maps.MapsLookupError:
            info = None
        if info is not None:
            rec.name, rec.address, rec.city = info.name[:200], info.address[:300], info.city[:100]
            rec.latitude, rec.longitude = info.latitude, info.longitude
    existing = _find_existing(rec.google_maps_url, rec.name, rec.city)
    if existing is not None:
        return existing, False
    restaurant = Restaurant.objects.create(
        name=rec.name or "Unnamed place",
        address=rec.address,
        city=rec.city,
        latitude=rec.latitude,
        longitude=rec.longitude,
        google_maps_url=rec.google_maps_url,
        notes=rec.comment,
        recommended_by=rec.recommended_by,
        tried=False,
    )
    return restaurant, True


@staff_required
@require_POST
def manage_suggestion_action(request, pk, action):
    rec = get_object_or_404(Recommendation, pk=pk, status=Recommendation.Status.PENDING)
    rec.decided_at = timezone.now()
    if action == "approve":
        restaurant, created = _restaurant_from(rec)
        rec.restaurant = restaurant
        rec.status = Recommendation.Status.APPROVED
        rec.save()
        if not created:
            messages.warning(request, f"{restaurant.name} was already on your list, so nothing new was added.")
        elif not rec.name:
            messages.warning(request, "Added, but the link couldn't be read. Please fill in the details.")
            return redirect("manage:rate", restaurant.pk)
        else:
            messages.success(request, f"Added {restaurant.name} to your to-try list.")
    elif action == "reject":
        rec.status = Recommendation.Status.REJECTED
        rec.save()
        messages.success(request, f"Declined {rec.name or 'the suggestion'} from {rec.recommended_by}.")
    return redirect("manage:suggestions")
