from decimal import Decimal
from unittest import mock

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from restaurants import maps
from restaurants.models import Cuisine, Restaurant


class RestaurantModelTests(TestCase):
    def test_overall_is_independent_of_other_ratings(self):
        r = Restaurant.objects.create(name="A", quality_rating=5, price_rating=4, service_rating=4)
        self.assertIsNone(r.overall_rating)
        self.assertTrue(r.tried)
        r.overall_rating = Decimal("3.5")
        r.save()
        r.refresh_from_db()
        self.assertEqual(r.overall_rating, Decimal("3.5"))

    def test_overall_alone_marks_as_tried(self):
        r = Restaurant.objects.create(name="A", overall_rating=Decimal("4.3"))
        self.assertTrue(r.tried)

    def test_no_ratings_means_to_try(self):
        r = Restaurant.objects.create(name="A")
        self.assertIsNone(r.overall_rating)
        self.assertFalse(r.tried)


class ManageViewTests(TestCase):
    def setUp(self):
        self.owner = get_user_model().objects.create_user("jc", password="pw", is_staff=True)

    def test_owner_pages_need_login(self):
        for name in ("manage:list", "manage:add", "manage:import"):
            response = self.client.get(reverse(name))
            self.assertEqual(response.status_code, 302, name)
            self.assertIn(reverse("login"), response["Location"])

    def test_friends_without_staff_cannot_edit(self):
        get_user_model().objects.create_user("friend", password="pw")
        self.client.login(username="friend", password="pw")
        self.assertEqual(self.client.get(reverse("manage:add")).status_code, 302)

    def test_home_is_private_but_open_to_owner(self):
        Restaurant.objects.create(name="Casa Lucio", city="Madrid")
        response = self.client.get(reverse("home"))
        self.assertContains(response, "This site is private", status_code=403)
        self.assertNotContains(response, "Casa Lucio", status_code=403)
        self.client.login(username="jc", password="pw")
        self.assertContains(self.client.get(reverse("home")), "Casa Lucio")


    def test_add_and_rate(self):
        self.client.login(username="jc", password="pw")
        self.assertContains(self.client.get(reverse("manage:add")), "Fill from link")
        response = self.client.post(
            reverse("manage:add"),
            {
                "name": "Coque",
                "cuisine_names": "Spanish, Fine dining",
                "price_range": "4",
                "city": "Madrid",
                "overall_rating": "4.7",
                "quality_rating": "5",
                "price_rating": "3.5",
                "service_rating": "4.3",
                "notes": "Tasting menu",
            },
        )
        self.assertRedirects(response, reverse("manage:list"))
        r = Restaurant.objects.get(name="Coque")
        self.assertEqual(sorted(r.cuisine_names), ["Fine dining", "Spanish"])
        self.assertEqual(r.overall_rating, Decimal("4.7"))
        self.assertEqual(r.price_rating, Decimal("3.5"))
        self.assertEqual(r.service_rating, Decimal("4.3"))

        # The edit page shows the cuisines as a list, and suggests known ones.
        page = self.client.get(reverse("manage:rate", args=[r.pk]))
        self.assertContains(page, 'value="Fine dining, Spanish"')
        self.assertContains(page, '<button type="button" class="chip">Spanish</button>', html=True)

        # Re-rate; cuisines are matched case-insensitively and duplicates dropped.
        response = self.client.post(
            reverse("manage:rate", args=[r.pk]),
            {"name": "Coque", "cuisine_names": "spanish; SPANISH, Tapas", "overall_rating": "4", "quality_rating": "4", "price_rating": "", "service_rating": ""},
        )
        self.assertEqual(response.status_code, 302)
        r.refresh_from_db()
        self.assertEqual(r.overall_rating, Decimal("4.0"))
        self.assertIsNone(r.price_rating)
        self.assertEqual(sorted(r.cuisine_names), ["Spanish", "Tapas"])
        self.assertEqual(Cuisine.objects.count(), 3)

        # Clearing the field removes all cuisines.
        self.client.post(reverse("manage:rate", args=[r.pk]), {"name": "Coque", "cuisine_names": ""})
        self.assertEqual(r.cuisine_names, [])

    def test_rating_page_shows_saved_link(self):
        self.client.login(username="jc", password="pw")
        r = Restaurant.objects.create(name="Coque", google_maps_url="https://maps.app.goo.gl/abc")
        self.assertContains(self.client.get(reverse("manage:rate", args=[r.pk])), 'value="https://maps.app.goo.gl/abc"')
        self.assertContains(
            self.client.get(reverse("manage:add"), {"url": "https://maps.app.goo.gl/new"}),
            'value="https://maps.app.goo.gl/new"',
        )

    def test_rejects_out_of_range_rating(self):
        self.client.login(username="jc", password="pw")
        for bad in ({"quality_rating": "7"}, {"overall_rating": "-1"}, {"service_rating": "4.25"}):
            response = self.client.post(reverse("manage:add"), {"name": "X", **bad})
            self.assertEqual(response.status_code, 200, bad)
        self.assertFalse(Restaurant.objects.exists())

    def test_rating_page_has_star_pickers_with_decimal_boxes(self):
        self.client.login(username="jc", password="pw")
        r = Restaurant.objects.create(name="Coque", overall_rating=Decimal("4.3"))
        page = self.client.get(reverse("manage:rate", args=[r.pk]))
        self.assertContains(page, 'class="star-picker"', count=4)
        self.assertContains(page, 'name="overall_rating" value="4.3"')
        self.assertContains(page, 'step="0.1"')

    def test_delete(self):
        self.client.login(username="jc", password="pw")
        r = Restaurant.objects.create(name="Gone")
        self.client.post(reverse("manage:delete", args=[r.pk]))
        self.assertFalse(Restaurant.objects.exists())

    @mock.patch.object(maps, "lookup_place")
    def test_lookup_endpoint(self, lookup):
        lookup.return_value = maps.PlaceInfo(name="Alright", city="Madrid", latitude=Decimal("40.439196"), longitude=Decimal("-3.700322"))
        self.client.login(username="jc", password="pw")
        response = self.client.get(reverse("manage:lookup"), {"url": "https://maps.app.goo.gl/x"})
        self.assertEqual(response.json()["place"]["name"], "Alright")
        self.assertEqual(response.json()["place"]["latitude"], "40.439196")

        lookup.side_effect = maps.MapsLookupError("nope")
        response = self.client.get(reverse("manage:lookup"), {"url": "bad"})
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.json()["error"], "nope")


class ImportTests(TestCase):
    def setUp(self):
        get_user_model().objects.create_user("jc", password="pw", is_staff=True)
        self.client.login(username="jc", password="pw")

    def test_preview_lists_links_and_flags_existing(self):
        Restaurant.objects.create(name="Old", google_maps_url="https://maps.app.goo.gl/old")
        response = self.client.post(
            reverse("manage:import"),
            {"text": "mira https://maps.app.goo.gl/old y https://maps.app.goo.gl/new", "recommended_by": "Ana"},
        )
        self.assertContains(response, "Found <strong>2</strong> links")
        self.assertContains(response, 'data-exists="1"')
        self.assertContains(response, 'data-recommended-by="Ana"')

    @mock.patch.object(maps, "lookup_place")
    def test_import_one_creates_to_try_entry(self, lookup):
        lookup.return_value = maps.PlaceInfo(name="Alright", address="Calle X, 1", city="Madrid", latitude=Decimal("40.1"), longitude=Decimal("-3.1"))
        response = self.client.post(reverse("manage:import_one"), {"url": "https://maps.app.goo.gl/a", "recommended_by": "Ana"})
        self.assertEqual(response.json()["status"], "created")
        r = Restaurant.objects.get()
        self.assertEqual((r.name, r.city, r.recommended_by, r.tried), ("Alright", "Madrid", "Ana", False))

        # Same link again is skipped without a lookup.
        lookup.reset_mock()
        response = self.client.post(reverse("manage:import_one"), {"url": "https://maps.app.goo.gl/a"})
        self.assertEqual(response.json()["status"], "skipped")
        lookup.assert_not_called()

        # A different link to the same place is skipped too.
        response = self.client.post(reverse("manage:import_one"), {"url": "https://maps.app.goo.gl/b"})
        self.assertEqual(response.json()["status"], "skipped")
        self.assertEqual(Restaurant.objects.count(), 1)

    @mock.patch.object(maps, "lookup_place", side_effect=maps.MapsLookupError("Google says this link doesn't exist."))
    def test_import_one_reports_failure(self, _lookup):
        response = self.client.post(reverse("manage:import_one"), {"url": "https://maps.app.goo.gl/dead"})
        self.assertEqual(response.json()["status"], "failed")
        self.assertFalse(Restaurant.objects.exists())


class PublicPageTests(TestCase):
    def setUp(self):
        get_user_model().objects.create_user("jc", password="pw", is_staff=True)
        self.client.login(username="jc", password="pw")

    def test_sends_restaurants_and_filter_options(self):
        spanish = Cuisine.objects.create(name="Spanish")
        bbq = Cuisine.objects.create(name="BBQ")
        coque = Restaurant.objects.create(
            name="Coque", city="Madrid", price_range="4",
            latitude=Decimal("40.430686"), longitude=Decimal("-3.690514"),
            overall_rating=Decimal("4.6"), quality_rating=5, price_rating=Decimal("3.5"), service_rating=5,
            notes="<b>Book ahead</b>",
        )
        coque.cuisines.set([spanish, bbq])
        Restaurant.objects.create(name="Disfrutar", city="Barcelona")
        response = self.client.get(reverse("home"))
        self.assertEqual(response.context["cities"], ["Barcelona", "Madrid"])
        self.assertEqual(response.context["cuisines"], ["BBQ", "Spanish"])
        coque = next(r for r in response.context["restaurants_data"] if r["name"] == "Coque")
        self.assertEqual(coque["overall"], 4.6)
        self.assertEqual(coque["value"], 3.5)
        self.assertEqual(coque["quality"], 5.0)
        self.assertEqual(sorted(coque["cuisines"]), ["BBQ", "Spanish"])
        self.assertEqual(coque["price"], "€€€€")
        self.assertEqual(coque["priceLevel"], 4)
        self.assertEqual(coque["lat"], 40.430686)
        self.assertTrue(coque["tried"])
        to_try = next(r for r in response.context["restaurants_data"] if r["name"] == "Disfrutar")
        self.assertIsNone(to_try["overall"])
        self.assertFalse(to_try["tried"])
        # Notes are escaped inside the JSON block, never rendered as HTML.
        self.assertNotContains(response, "<b>Book ahead</b>")


class HealthCheckTests(TestCase):
    def test_healthz(self):
        response = self.client.get("/healthz/")
        self.assertEqual(response.content, b"ok")
