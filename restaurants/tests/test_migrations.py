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

    def tearDown(self):
        self.migrate(MigrationExecutor(connection).loader.graph.leaf_nodes())
