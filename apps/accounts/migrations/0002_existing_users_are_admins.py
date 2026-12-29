from django.db import migrations


def keep_admin_access(apps, schema_editor):
    # Before staff accounts existed, every login was an admin. Keep it that way.
    apps.get_model("auth", "User").objects.update(is_staff=True)


class Migration(migrations.Migration):
    dependencies = [("accounts", "0001_initial"), ("auth", "0012_alter_user_first_name_max_length")]
    operations = [migrations.RunPython(keep_admin_access, migrations.RunPython.noop)]
