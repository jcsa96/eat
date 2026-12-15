"""Keep the whole site private.

Visitors need either the owner's login or a personal invite link
(/i/<token>). Opening a valid invite link stores the invite in the browser's
session for a year; the invite is checked again on every request, so
cancelling it or letting it expire locks that friend out straight away.
"""

from datetime import timedelta

from django.shortcuts import render
from django.utils import timezone

from .models import Invite

SESSION_KEY = "invite_id"
INVITE_SESSION_AGE = timedelta(days=365)

# Paths that never need an invite. The owner area has its own login.
OPEN_PREFIXES = ("/i/", "/accounts/", "/admin/", "/manage/", "/static/", "/healthz/", "/robots.txt")


def is_owner(user):
    return user.is_authenticated and user.is_active and user.is_staff


def current_invite(request):
    """The valid invite this browser was let in with, or None."""
    invite_id = request.session.get(SESSION_KEY)
    if invite_id is None:
        return None
    invite = Invite.objects.filter(pk=invite_id).first()
    if invite is None or not invite.is_active:
        request.session.pop(SESSION_KEY, None)
        return None
    return invite


def private_page(request, reason="", status=403):
    return render(request, "restaurants/private.html", {"reason": reason}, status=status)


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
        invite = current_invite(request)
        if invite is None:
            return False
        now = timezone.now()
        if invite.last_used_at is None or now - invite.last_used_at > timedelta(hours=1):
            Invite.objects.filter(pk=invite.pk).update(last_used_at=now)
        return True
