from decimal import Decimal
from unittest import mock

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from restaurants import maps
from restaurants.models import Invite, Recommendation, Restaurant

URL = "https://maps.app.goo.gl/abc123"
PLACE = maps.PlaceInfo(
    name="Casa Dani", address="Calle de Ayala 28", city="Madrid",
    latitude=Decimal("40.425"), longitude=Decimal("-3.684"),
)


class AboutPageTests(TestCase):
    def setUp(self):
        self.invite = Invite.objects.create(name="Ana")
        self.client.post(reverse("invite", args=[self.invite.token]))

    def recommend(self, url=URL, comment="Best tortilla in town", place=PLACE):
        with mock.patch.object(maps, "lookup_place", return_value=place) as lookup:
            if isinstance(place, Exception):
                lookup.side_effect = place
            return self.client.post(reverse("recommend"), {"google_maps_url": url, "comment": comment})

    def test_pages_are_private(self):
        self.assertContains(self.client.get(reverse("about")), "About the rating")
        self.assertContains(self.client.get(reverse("recommend")), "Send recommendation")
        self.client.cookies.clear()
        self.assertEqual(self.client.get(reverse("about")).status_code, 403)
        self.assertEqual(self.client.get(reverse("recommend")).status_code, 403)

    def test_about_page_shows_scale(self):
        page = self.client.get(reverse("about"))
        self.assertContains(page, "Don't go.")
        self.assertContains(page, "Great places where it's hard to miss.")
        for step in range(6):
            self.assertContains(page, f">{step}</span>")
        self.assertNotContains(page, "Send recommendation")

    def test_recommend_page_signs_with_invite_name(self):
        self.assertContains(self.client.get(reverse("recommend")), "Recommended by <strong>Ana</strong>")

    def test_recommendation_waits_for_approval(self):
        response = self.recommend()
        self.assertRedirects(response, reverse("recommend") + "?sent=1", fetch_redirect_response=False)
        rec = Recommendation.objects.get()
        self.assertEqual((rec.name, rec.city, rec.recommended_by, rec.invite), ("Casa Dani", "Madrid", "Ana", self.invite))
        self.assertEqual(rec.status, Recommendation.Status.PENDING)
        self.assertFalse(Restaurant.objects.exists())
        self.assertContains(self.client.get(reverse("recommend")), "Waiting for approval")

    def test_only_google_maps_links(self):
        response = self.recommend(url="https://example.com/place")
        self.assertContains(response, "Paste a Google Maps link")
        self.assertFalse(Recommendation.objects.exists())

    def test_unreadable_link_is_still_accepted(self):
        self.recommend(place=maps.MapsLookupError("nope"))
        self.assertEqual(Recommendation.objects.get().name, "")

    def test_places_already_on_the_list_are_refused(self):
        Restaurant.objects.create(name="Casa Dani", city="Madrid")
        self.assertContains(self.recommend(), "Casa Dani is already on the list.")
        self.assertFalse(Recommendation.objects.exists())

    def test_same_place_twice_is_refused(self):
        self.recommend()
        self.assertContains(self.recommend(), "already suggested")
        self.assertEqual(Recommendation.objects.count(), 1)


class SuggestionApprovalTests(TestCase):
    def setUp(self):
        self.owner = get_user_model().objects.create_user("jc", password="pw", is_staff=True)
        self.rec = Recommendation.objects.create(
            google_maps_url=URL, comment="Best tortilla in town", recommended_by="Ana",
            name="Casa Dani", address="Calle de Ayala 28", city="Madrid",
            latitude=Decimal("40.425"), longitude=Decimal("-3.684"),
        )

    def act(self, action):
        return self.client.post(reverse("manage:suggestion_action", args=[self.rec.pk, action]))

    def test_owner_only(self):
        self.assertEqual(self.client.get(reverse("manage:suggestions")).status_code, 302)
        self.assertEqual(self.act("approve").status_code, 302)
        self.assertFalse(Restaurant.objects.exists())

    def test_approve_adds_to_try_entry(self):
        self.client.login(username="jc", password="pw")
        self.assertContains(self.client.get(reverse("manage:suggestions")), "Best tortilla in town")
        self.assertContains(self.client.get(reverse("manage:list")), 'Suggestions <span class="count">1</span>')
        self.act("approve")
        r = Restaurant.objects.get()
        self.assertEqual((r.name, r.city, r.notes, r.recommended_by, r.google_maps_url), ("Casa Dani", "Madrid", "Best tortilla in town", "Ana", URL))
        self.assertFalse(r.tried)
        self.rec.refresh_from_db()
        self.assertEqual((self.rec.status, self.rec.restaurant), (Recommendation.Status.APPROVED, r))
        # Can't be approved twice.
        self.assertEqual(self.act("approve").status_code, 404)

    def test_decline(self):
        self.client.login(username="jc", password="pw")
        self.act("reject")
        self.rec.refresh_from_db()
        self.assertEqual(self.rec.status, Recommendation.Status.REJECTED)
        self.assertFalse(Restaurant.objects.exists())

    def test_approving_unreadable_link_opens_editor(self):
        Recommendation.objects.filter(pk=self.rec.pk).update(name="", city="")
        self.client.login(username="jc", password="pw")
        with mock.patch.object(maps, "lookup_place", side_effect=maps.MapsLookupError("nope")):
            response = self.act("approve")
        r = Restaurant.objects.get()
        self.assertRedirects(response, reverse("manage:rate", args=[r.pk]), fetch_redirect_response=False)
        self.assertEqual(r.recommended_by, "Ana")
