from django.db import migrations, models
import django.db.models.deletion
import django.utils.timezone


class Migration(migrations.Migration):
    dependencies = [("patients", "0003_alter_patient_code_and_more")]
    operations = [migrations.CreateModel(
        name="RecordPull",
        fields=[
            ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
            ("at", models.DateTimeField(db_index=True, default=django.utils.timezone.now)),
            ("source", models.CharField(choices=[("copy", "Copy button"), ("api", "API request")], max_length=10)),
            ("by", models.CharField(blank=True, max_length=150)),
            ("patient", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE,
                                          related_name="pulls", to="patients.patient")),
        ],
        options={"ordering": ["-at", "-pk"]},
    )]
