from django.db import migrations, models


def copy_names(apps, schema_editor):
    UAResult = apps.get_model("ua", "UAResult")
    for row in UAResult._base_manager.filter(requesting_physician__isnull=False):
        row.physician_name = row.requesting_physician.name
        row.save(update_fields=["physician_name"])


class Migration(migrations.Migration):
    dependencies = [("ua", "0001_initial")]
    operations = [
        migrations.AddField("uaresult", "physician_name",
                            models.CharField(blank=True, max_length=150, verbose_name="Requesting physician")),
        migrations.RunPython(copy_names, migrations.RunPython.noop),
    ]
