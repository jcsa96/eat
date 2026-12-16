from decimal import Decimal

from django.db import connection
from django.db.migrations.executor import MigrationExecutor
from django.test import TransactionTestCase


class CuisineTagsMigrationTests(TransactionTestCase):
    """0002 keeps each restaurant's cuisine and splits combined ones."""

    before = [("restaurants", "0001_initial")]
    after = [("restaurants", "0002_cuisines_as_tags")]

    def migrate(self, target):
        executor = MigrationExecutor(connection)
        executor.loader.build_graph()
        executor.migrate(target)
        return executor.loader.project_state(target).apps

    def test_existing_cuisines_become_tags(self):
        apps = self.migrate(self.before)
        Cuisine = apps.get_model("restaurants", "Cuisine")
        Restaurant = apps.get_model("restaurants", "Restaurant")
        spanish = Cuisine.objects.create(name="Spanish")
        combo = Cuisine.objects.create(name="American / BBQ")
        Restaurant.objects.create(name="Coque", cuisine=spanish)
        Restaurant.objects.create(name="Smokehouse", cuisine=combo)
        Restaurant.objects.create(name="Unknown")

        apps = self.migrate(self.after)
        Cuisine = apps.get_model("restaurants", "Cuisine")
        Restaurant = apps.get_model("restaurants", "Restaurant")

        def names(name):
            return sorted(c.name for c in Restaurant.objects.get(name=name).cuisines.all())

        self.assertEqual(names("Coque"), ["Spanish"])
        self.assertEqual(names("Smokehouse"), ["American", "BBQ"])
        self.assertEqual(names("Unknown"), [])
        self.assertEqual(sorted(Cuisine.objects.values_list("name", flat=True)), ["American", "BBQ", "Spanish"])

    def test_overall_ratings_are_kept_and_rounded(self):
        apps = self.migrate([("restaurants", "0002_cuisines_as_tags")])
        Restaurant = apps.get_model("restaurants", "Restaurant")
        Restaurant.objects.create(name="A", quality_rating=5, price_rating=4, service_rating=4, overall_rating=Decimal("4.33"))
        Restaurant.objects.create(name="B")

        apps = self.migrate([("restaurants", "0003_independent_decimal_ratings")])
        Restaurant = apps.get_model("restaurants", "Restaurant")
        a = Restaurant.objects.get(name="A")
        self.assertEqual(a.overall_rating, Decimal("4.3"))
        self.assertEqual(a.quality_rating, Decimal("5.0"))
        self.assertIsNone(Restaurant.objects.get(name="B").overall_rating)

    def tearDown(self):
        self.migrate(MigrationExecutor(connection).loader.graph.leaf_nodes())


class InviteCodeMigrationTests(TransactionTestCase):
    """0007 gives every existing invite its own access code."""

    def migrate(self, target):
        executor = MigrationExecutor(connection)
        executor.loader.build_graph()
        executor.migrate(target)
        return executor.loader.project_state(target).apps

    def test_existing_invites_get_codes(self):
        apps = self.migrate([("restaurants", "0006_recommendations")])
        Invite = apps.get_model("restaurants", "Invite")
        for name in ("Ana", "Bea", "Carlos"):
            Invite.objects.create(name=name, token=f"token-{name}")

        apps = self.migrate([("restaurants", "0007_invite_code")])
        codes = list(apps.get_model("restaurants", "Invite").objects.values_list("code", flat=True))
        self.assertEqual(len(codes), 3)
        self.assertEqual(len(set(codes)), 3)
        self.assertTrue(all(len(c) == 8 for c in codes))

    def tearDown(self):
        self.migrate(MigrationExecutor(connection).loader.graph.leaf_nodes())
