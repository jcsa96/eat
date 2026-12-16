"""Keep the whole site private.

Visitors need either the owner's login or a personal invite link
(/i/<token>). Opening the link shows a page with a button; pressing it lets
that device in for a year and records it (IP address, browser). The device
and its invite are checked again on every request, so cancelling the invite,
letting it expire or removing the device locks it out straight away.

The button matters: WhatsApp and other apps open links themselves to build
a preview, and those visits must not use up the invite's devices.

Each invite also has a short access code (ABCD-EFGH). Typing it on the
landing page does exactly what pressing the link's button does. Wrong codes
are counted per IP address so nobody can guess their way in.
"""

import ipaddress
from datetime import timedelta

from django.core.cache import cache
from django.shortcuts import render
from django.utils import timezone

from .models import Invite, InviteDevice

DEVICE_SESSION_KEY = "invite_device_id"
LEGACY_SESSION_KEY = "invite_id"  # sessions created before devices were recorded
INVITE_SESSION_AGE = timedelta(days=365)
TOUCH_EVERY = timedelta(hours=1)
CODE_TRIES = 10  # wrong codes allowed from one IP address...
CODE_TRIES_WINDOW = timedelta(minutes=15)  # ...in this long

# Paths that never need an invite. The owner area has its own login.
OPEN_PREFIXES = ("/i/", "/accounts/", "/admin/", "/manage/", "/static/", "/healthz/", "/robots.txt")


def is_owner(user):
    return user.is_authenticated and user.is_active and user.is_staff


def client_ip(request):
    """The visitor's IP. Nginx passes it in X-Real-IP; the app is only reachable through Nginx."""
    candidates = [
        request.headers.get("X-Real-IP", ""),
        request.headers.get("X-Forwarded-For", "").split(",")[0],
        request.META.get("REMOTE_ADDR", ""),
    ]
    for value in candidates:
        try:
            return str(ipaddress.ip_address(value.strip()))
        except ValueError:
            continue
    return None


def register_device(request, invite):
    """Let this browser in with ``invite`` and remember it as one of its devices."""
    device = InviteDevice.objects.create(
        invite=invite, ip=client_ip(request), user_agent=request.headers.get("User-Agent", "")[:400]
    )
    Invite.objects.filter(pk=invite.pk).update(last_used_at=timezone.now())
    request.session.cycle_key()
    request.session.pop(LEGACY_SESSION_KEY, None)
    request.session[DEVICE_SESSION_KEY] = device.pk
    request.session.set_expiry(INVITE_SESSION_AGE)
    return device


def forget_device(request):
    request.session.pop(DEVICE_SESSION_KEY, None)
    request.session.pop(LEGACY_SESSION_KEY, None)


def current_device(request):
    """The device record this browser was let in with, if it's still valid."""
    device_id = request.session.get(DEVICE_SESSION_KEY)
    if device_id is not None:
        device = InviteDevice.objects.select_related("invite").filter(pk=device_id).first()
        if device is None or not device.invite.is_active:
            forget_device(request)
            return None
        return device

    # Let in before devices were recorded: record this one now.
    invite_id = request.session.get(LEGACY_SESSION_KEY)
    if invite_id is not None:
        invite = Invite.objects.filter(pk=invite_id).first()
        if invite is None or not invite.is_active:
            forget_device(request)
            return None
        return register_device(request, invite)
    return None


def _tries_key(request):
    return f"code-tries:{client_ip(request) or 'unknown'}"


def too_many_code_tries(request):
    return cache.get(_tries_key(request), 0) >= CODE_TRIES


def count_wrong_code(request):
    key = _tries_key(request)
    if cache.add(key, 1, int(CODE_TRIES_WINDOW.total_seconds())):
        return
    try:
        cache.incr(key)
    except ValueError:  # expired in between
        cache.set(key, 1, int(CODE_TRIES_WINDOW.total_seconds()))


def private_page(request, reason="", status=403, code=""):
    return render(request, "restaurants/private.html", {"reason": reason, "code": code}, status=status)


class PrivateSiteMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        if not request.path.startswith(OPEN_PREFIXES) and not self.allowed(request):
            response = private_page(request)
        else:
            response = self.get_response(request)
        # Private site: ask search engines not to index anything.
        response.headers.setdefault("X-Robots-Tag", "noindex, nofollow")
        return response

    def allowed(self, request):
        if is_owner(request.user):
            return True
        device = current_device(request)
        if device is None:
            return False
        now = timezone.now()
        if now - device.last_seen_at > TOUCH_EVERY:
            InviteDevice.objects.filter(pk=device.pk).update(last_seen_at=now, ip=client_ip(request))
            Invite.objects.filter(pk=device.invite_id).update(last_used_at=now)
        return True
