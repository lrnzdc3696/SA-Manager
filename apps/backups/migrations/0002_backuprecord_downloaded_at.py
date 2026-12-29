from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("backups", "0001_initial")]
    operations = [migrations.AddField("backuprecord", "downloaded_at", models.DateTimeField(blank=True, null=True))]
