from datetime import timedelta

from django.contrib.auth import get_user_model
from django.test import Client, TestCase
from django.urls import reverse
from django.utils import timezone

from restaurants.models import Invite, Restaurant


class PrivateSiteTests(TestCase):
    def setUp(self):
        Restaurant.objects.create(name="Casa Lucio", city="Madrid")
        self.invite = Invite.objects.create(name="Ana", max_devices=2)
        self.link = reverse("invite", args=[self.invite.token])

    def test_visitors_without_invite_see_private_page(self):
        for path in ("/", "/anything/"):
            response = self.client.get(path)
            self.assertEqual(response.status_code, 403, path)
            self.assertContains(response, "This site is private", status_code=403)

    def test_open_paths(self):
        self.assertEqual(self.client.get("/healthz/").status_code, 200)
        self.assertEqual(self.client.get(reverse("login")).status_code, 200)
        self.assertEqual(self.client.get(reverse("manage:list")).status_code, 302)  # to login

    def test_search_engines_are_told_to_stay_away(self):
        robots = self.client.get("/robots.txt")
        self.assertEqual(robots.content, b"User-agent: *\nDisallow: /\n")
        self.assertEqual(self.client.get("/")["X-Robots-Tag"], "noindex, nofollow")

    def test_invite_link_unlocks_device_for_a_year(self):
        response = self.client.get(self.link)
        self.assertRedirects(response, reverse("home"))
        self.assertContains(self.client.get("/"), "Casa Lucio")
        self.assertGreater(self.client.session.get_expiry_age(), 364 * 24 * 3600)
        self.invite.refresh_from_db()
        self.assertEqual(self.invite.devices_used, 1)
        self.assertIsNotNone(self.invite.last_used_at)

        # Opening the link again on the same device doesn't use up another device.
        self.client.get(self.link)
        self.invite.refresh_from_db()
        self.assertEqual(self.invite.devices_used, 1)

    def test_device_limit(self):
        Client().get(self.link)
        Client().get(self.link)
        third = Client()
        response = third.get(self.link)
        self.assertContains(response, "as many devices as it allows", status_code=403)
        self.assertEqual(third.get("/").status_code, 403)

    def test_cancelling_locks_out_devices_already_in(self):
        self.client.get(self.link)
        self.assertEqual(self.client.get("/").status_code, 200)
        self.invite.revoked = True
        self.invite.save()
        self.assertEqual(self.client.get("/").status_code, 403)
        self.assertContains(self.client.get(self.link), "expired or was cancelled", status_code=403)

    def test_expired_invite(self):
        self.client.get(self.link)
        Invite.objects.filter(pk=self.invite.pk).update(expires_at=timezone.now() - timedelta(minutes=1))
        self.assertEqual(self.client.get("/").status_code, 403)

    def test_unknown_link(self):
        self.assertEqual(self.client.get(reverse("invite", args=["nope"])).status_code, 403)

    def test_invited_friends_cannot_edit(self):
        self.client.get(self.link)
        self.assertEqual(self.client.get(reverse("manage:add")).status_code, 302)
        self.assertEqual(self.client.get(reverse("manage:invites")).status_code, 302)


class ManageInvitesTests(TestCase):
    def setUp(self):
        get_user_model().objects.create_user("jc", password="pw", is_staff=True)
        self.client.login(username="jc", password="pw")

    def test_create_copy_cancel_restore_reset_delete(self):
        response = self.client.post(reverse("manage:invites"), {"name": "Ana", "max_devices": "3", "expires_in": "30"})
        invite = Invite.objects.get()
        self.assertRedirects(response, reverse("manage:invites") + f"#invite-{invite.pk}")
        self.assertAlmostEqual(
            (invite.expires_at - timezone.now()).total_seconds(), 30 * 24 * 3600, delta=60
        )
        page = self.client.get(reverse("manage:invites"))
        self.assertContains(page, f"http://testserver/i/{invite.token}/")

        Client().get(invite.get_absolute_url())
        self.client.post(reverse("manage:invite_action", args=[invite.pk, "reset"]))
        invite.refresh_from_db()
        self.assertEqual(invite.devices_used, 0)

        self.client.post(reverse("manage:invite_action", args=[invite.pk, "cancel"]))
        invite.refresh_from_db()
        self.assertTrue(invite.revoked)
        self.client.post(reverse("manage:invite_action", args=[invite.pk, "restore"]))
        invite.refresh_from_db()
        self.assertFalse(invite.revoked)

        self.client.post(reverse("manage:invite_action", args=[invite.pk, "delete"]))
        self.assertFalse(Invite.objects.exists())

    def test_never_expires_by_default(self):
        self.client.post(reverse("manage:invites"), {"name": "Ana", "max_devices": "3", "expires_in": ""})
        self.assertIsNone(Invite.objects.get().expires_at)

    def test_actions_need_post(self):
        invite = Invite.objects.create(name="Ana")
        self.assertEqual(self.client.get(reverse("manage:invite_action", args=[invite.pk, "delete"])).status_code, 405)
