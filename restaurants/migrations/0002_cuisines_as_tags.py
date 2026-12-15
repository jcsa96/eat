"""Replace the single cuisine with several cuisines per restaurant.

Each restaurant keeps its current cuisine. A cuisine typed as a list, such as
"American, BBQ" or "American / BBQ", is split into separate cuisines.
"""

import re

from django.db import migrations, models

SEPARATORS = re.compile(r"\s*[,/;]\s*")


def split_names(text):
    return [" ".join(part.split()) for part in SEPARATORS.split(text or "") if part.strip()]


def copy_to_tags(apps, schema_editor):
    Cuisine = apps.get_model("restaurants", "Cuisine")
    Restaurant = apps.get_model("restaurants", "Restaurant")

    def get_cuisine(name):
        return Cuisine.objects.filter(name__iexact=name).first() or Cuisine.objects.create(name=name)

    combined = set()
    for restaurant in Restaurant.objects.exclude(cuisine=None).select_related("cuisine"):
        names = split_names(restaurant.cuisine.name)
        if len(names) > 1:
            combined.add(restaurant.cuisine.pk)
        restaurant.cuisine_tags.set([get_cuisine(name) for name in names])

    # "American, BBQ" is now two cuisines; drop the combined one.
    Cuisine.objects.filter(pk__in=combined, cuisine_tagged=None).delete()


def copy_back(apps, schema_editor):
    Restaurant = apps.get_model("restaurants", "Restaurant")
    Cuisine = apps.get_model("restaurants", "Cuisine")
    for restaurant in Restaurant.objects.prefetch_related("cuisine_tags"):
        names = sorted(c.name for c in restaurant.cuisine_tags.all())
        if names:
            name = ", ".join(names)[:60]
            restaurant.cuisine = Cuisine.objects.filter(name=name).first() or Cuisine.objects.create(name=name)
            restaurant.save(update_fields=["cuisine"])


class Migration(migrations.Migration):
    dependencies = [("restaurants", "0001_initial")]

    operations = [
        migrations.AddField(
            model_name="restaurant",
            name="cuisine_tags",
            field=models.ManyToManyField(blank=True, related_name="cuisine_tagged", to="restaurants.cuisine"),
        ),
        migrations.RunPython(copy_to_tags, copy_back),
        migrations.RemoveField(model_name="restaurant", name="cuisine"),
        migrations.RenameField(model_name="restaurant", old_name="cuisine_tags", new_name="cuisines"),
        migrations.AlterField(
            model_name="restaurant",
            name="cuisines",
            field=models.ManyToManyField(blank=True, related_name="restaurants", to="restaurants.cuisine"),
        ),
    ]
