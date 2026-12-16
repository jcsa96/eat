from django.db import migrations, models

import restaurants.models


def give_codes(apps, schema_editor):
    Invite = apps.get_model("restaurants", "Invite")
    used = set()
    for invite in Invite.objects.all():
        code = restaurants.models._new_invite_code()
        while code in used:
            code = restaurants.models._new_invite_code()
        used.add(code)
        invite.code = code
        invite.save(update_fields=["code"])


class Migration(migrations.Migration):

    dependencies = [
        ("restaurants", "0006_recommendations"),
    ]

    operations = [
        migrations.AddField(
            model_name="invite",
            name="code",
            field=models.CharField(editable=False, max_length=8, null=True),
        ),
        migrations.RunPython(give_codes, migrations.RunPython.noop),
        migrations.AlterField(
            model_name="invite",
            name="code",
            field=models.CharField(
                default=restaurants.models._new_invite_code, editable=False, max_length=8, unique=True
            ),
        ),
    ]
