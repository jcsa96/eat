from datetime import timedelta

from django.contrib.auth import get_user_model
from django.test import Client, TestCase
from django.urls import reverse
from django.utils import timezone

from restaurants import access
from restaurants.models import Invite, InviteDevice, Restaurant, describe_user_agent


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

    def open_invite(self, client=None, **headers):
        client = client or self.client
        page = client.get(self.link, **headers)
        self.assertContains(page, "Open the list")
        return client.post(self.link, **headers)

    def test_invite_link_unlocks_device_for_a_year(self):
        response = self.open_invite(
            HTTP_USER_AGENT="Mozilla/5.0 (iPhone; CPU iPhone OS 18_0 like Mac OS X) AppleWebKit/605.1.15 Version/18.0 Mobile/15E148 Safari/604.1",
            HTTP_X_REAL_IP="203.0.113.7",
        )
        self.assertRedirects(response, reverse("home"))
        self.assertContains(self.client.get("/"), "Casa Lucio")
        self.assertGreater(self.client.session.get_expiry_age(), 364 * 24 * 3600)
        device = InviteDevice.objects.get()
        self.assertEqual(device.ip, "203.0.113.7")
        self.assertEqual(device.browser, "iPhone · Safari")
        self.invite.refresh_from_db()
        self.assertIsNotNone(self.invite.last_used_at)

        # Opening the link again on the same device goes straight in.
        self.assertRedirects(self.client.get(self.link), reverse("home"))
        self.assertEqual(InviteDevice.objects.count(), 1)

    def test_link_previews_do_not_use_up_devices(self):
        for agent in ("WhatsApp/2.24.1 A", "facebookexternalhit/1.1", "TelegramBot (like TwitterBot)"):
            for _ in range(3):
                self.assertEqual(Client().get(self.link, HTTP_USER_AGENT=agent).status_code, 200)
        self.assertEqual(InviteDevice.objects.count(), 0)
        self.assertEqual(self.client.get("/").status_code, 403)

    def test_device_limit(self):
        self.open_invite(Client())
        self.open_invite(Client())
        third = Client()
        response = third.get(self.link)
        self.assertContains(response, "as many devices as it allows", status_code=403)
        self.assertContains(third.post(self.link), "as many devices as it allows", status_code=403)
        self.assertEqual(third.get("/").status_code, 403)

    def test_removing_a_device_locks_it_out_and_frees_a_slot(self):
        self.open_invite()
        self.assertEqual(self.client.get("/").status_code, 200)
        InviteDevice.objects.get().delete()
        self.assertEqual(self.client.get("/").status_code, 403)
        self.assertContains(self.client.get(self.link), "Open the list")

    def test_sessions_from_before_device_tracking_are_recorded(self):
        session = self.client.session
        session[access.LEGACY_SESSION_KEY] = self.invite.pk
        session.save()
        self.assertEqual(self.client.get("/", HTTP_X_REAL_IP="198.51.100.4").status_code, 200)
        self.assertEqual(InviteDevice.objects.get().ip, "198.51.100.4")
        self.assertEqual(self.client.get("/").status_code, 200)
        self.assertEqual(InviteDevice.objects.count(), 1)

    def test_cancelling_locks_out_devices_already_in(self):
        self.open_invite()
        self.assertEqual(self.client.get("/").status_code, 200)
        self.invite.revoked = True
        self.invite.save()
        self.assertEqual(self.client.get("/").status_code, 403)
        self.assertContains(self.client.get(self.link), "expired or was cancelled", status_code=403)

    def test_expired_invite(self):
        self.open_invite()
        Invite.objects.filter(pk=self.invite.pk).update(expires_at=timezone.now() - timedelta(minutes=1))
        self.assertEqual(self.client.get("/").status_code, 403)

    def test_unknown_link(self):
        self.assertEqual(self.client.get(reverse("invite", args=["nope"])).status_code, 403)

    def test_invited_friends_cannot_edit(self):
        self.open_invite()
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

        friend = Client()
        friend.post(invite.get_absolute_url(), HTTP_USER_AGENT="Mozilla/5.0 (Linux; Android 15) Chrome/131.0 Mobile Safari/537.36", REMOTE_ADDR="192.0.2.9")
        page = self.client.get(reverse("manage:invites"))
        self.assertContains(page, "Android · Chrome")
        self.assertContains(page, "192.0.2.9")
        device = InviteDevice.objects.get()
        self.client.post(reverse("manage:device_remove", args=[device.pk]))
        self.assertFalse(InviteDevice.objects.exists())
        self.assertEqual(friend.get("/").status_code, 403)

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


class DescribeUserAgentTests(TestCase):
    def test_examples(self):
        self.assertEqual(describe_user_agent("WhatsApp/2.24.1 i"), "WhatsApp link preview")
        self.assertEqual(describe_user_agent("Mozilla/5.0 (Macintosh; Intel Mac OS X 14_0) AppleWebKit/537.36 Chrome/131.0 Safari/537.36"), "Mac · Chrome")
        self.assertEqual(describe_user_agent("Mozilla/5.0 (Windows NT 10.0) Gecko/20100101 Firefox/133.0"), "Windows · Firefox")
        self.assertEqual(describe_user_agent(""), "Unknown device")
