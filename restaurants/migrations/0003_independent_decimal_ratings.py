"""Ratings become 0-5 with one decimal, and the overall rating is no longer
calculated. Each restaurant keeps its current overall rating (the old
average), rounded to one decimal, as its starting value.
"""

import django.core.validators
from decimal import Decimal
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("restaurants", "0002_cuisines_as_tags"),
    ]

    operations = [
        migrations.RunSQL(
            "UPDATE restaurants_restaurant SET overall_rating = ROUND(overall_rating, 1) "
            "WHERE overall_rating IS NOT NULL",
            migrations.RunSQL.noop,
        ),
        migrations.AlterField(
            model_name="restaurant",
            name="overall_rating",
            field=models.DecimalField(
                blank=True,
                decimal_places=1,
                max_digits=2,
                null=True,
                validators=[
                    django.core.validators.MinValueValidator(Decimal("0")),
                    django.core.validators.MaxValueValidator(Decimal("5")),
                ],
            ),
        ),
        migrations.AlterField(
            model_name="restaurant",
            name="price_rating",
            field=models.DecimalField(
                blank=True,
                decimal_places=1,
                max_digits=2,
                null=True,
                validators=[
                    django.core.validators.MinValueValidator(Decimal("0")),
                    django.core.validators.MaxValueValidator(Decimal("5")),
                ],
                verbose_name="value for money rating",
            ),
        ),
        migrations.AlterField(
            model_name="restaurant",
            name="quality_rating",
            field=models.DecimalField(
                blank=True,
                decimal_places=1,
                max_digits=2,
                null=True,
                validators=[
                    django.core.validators.MinValueValidator(Decimal("0")),
                    django.core.validators.MaxValueValidator(Decimal("5")),
                ],
            ),
        ),
        migrations.AlterField(
            model_name="restaurant",
            name="service_rating",
            field=models.DecimalField(
                blank=True,
                decimal_places=1,
                max_digits=2,
                null=True,
                validators=[
                    django.core.validators.MinValueValidator(Decimal("0")),
                    django.core.validators.MaxValueValidator(Decimal("5")),
                ],
            ),
        ),
    ]
