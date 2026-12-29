from django.db import migrations, models


def copy_doctor_names(apps, schema_editor):
    Settings = apps.get_model("settings_app", "SystemSettings")
    Doctor = apps.get_model("accounts", "Doctor")

    def for_age(age):
        for d in Doctor.objects.filter(is_active=True).order_by("min_age"):
            if d.min_age <= age and (d.max_age is None or age <= d.max_age):
                return d.name
        return ""

    for row in Settings.objects.all():
        pedia, adult = row.current_pedia_doctor, row.current_adult_doctor
        row.pedia_doctor_name = pedia.name if pedia and pedia.is_active else for_age(10)
        row.adult_doctor_name = adult.name if adult and adult.is_active else for_age(30)
        row.save(update_fields=["pedia_doctor_name", "adult_doctor_name"])


class Migration(migrations.Migration):
    dependencies = [("settings_app", "0003_adopt_new_parser_defaults"), ("accounts", "0001_initial")]
    operations = [
        migrations.AddField("systemsettings", "pedia_doctor_name", models.CharField(
            blank=True, max_length=150, verbose_name="Doctor for pedia (age 17 and below)")),
        migrations.AddField("systemsettings", "adult_doctor_name", models.CharField(
            blank=True, max_length=150, verbose_name="Doctor for adults (age 18 and up)")),
        migrations.AddField("systemsettings", "xray_name_template", models.CharField(
            default="{date} {surnames}", max_length=100, verbose_name="X-ray file name")),
        migrations.AddField("systemsettings", "urine_name_template", models.CharField(
            default="{date} {surnames}", max_length=100, verbose_name="Urine file name")),
        migrations.AddField("systemsettings", "reply_template", models.TextField(
            default="{code}      {name}      {birthday}\n{code}\n{name}\n{birthday}",
            verbose_name="Patient reply format")),
        migrations.RunPython(copy_doctor_names, migrations.RunPython.noop),
    ]
