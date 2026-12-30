from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("accounts", "0002_existing_users_are_admins"), migrations.swappable_dependency(settings.AUTH_USER_MODEL)]
    operations = [
        migrations.CreateModel(
            name="Profile",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("photo", models.FileField(blank=True, upload_to="avatars/")),
                ("user", models.OneToOneField(on_delete=models.deletion.CASCADE, related_name="profile", to="auth.user")),
            ],
        ),
    ]
