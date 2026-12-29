from django.db import migrations, models


class Migration(migrations.Migration):
    initial = True
    dependencies = []
    operations = [migrations.CreateModel(
        name="ApiKey",
        fields=[
            ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
            ("name", models.CharField(max_length=100, verbose_name="App name")),
            ("prefix", models.CharField(max_length=12)),
            ("key_hash", models.CharField(max_length=64, unique=True)),
            ("can_lookup", models.BooleanField(default=True, verbose_name="Look up patients (code, name, birthday)")),
            ("can_details", models.BooleanField(default=False, verbose_name="Also send sex, contact number and address")),
            ("is_active", models.BooleanField(default=True, verbose_name="Active")),
            ("created_at", models.DateTimeField(auto_now_add=True)),
            ("last_used_at", models.DateTimeField(blank=True, null=True)),
        ],
        options={"ordering": ["name", "pk"]},
    )]
