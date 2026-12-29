from django.db import models
from apps.core.models import TimestampMixin, SoftDeleteMixin
from apps.patients.models import Patient
from apps.accounts.models import Doctor


class UAResult(TimestampMixin, SoftDeleteMixin, models.Model):
    SEX_CHOICES = [("M", "Male"), ("F", "Female")]

    patient = models.ForeignKey(
        Patient, on_delete=models.PROTECT, related_name="ua_results",
        null=True, blank=True,
        help_text="Left blank when the patient isn't in the system yet — link it later once they're encoded.",
    )

    # Snapshot fields: captured at time of report, so historical reports
    # stay accurate even if the patient's record changes later.
    name = models.CharField(max_length=255)
    age = models.PositiveIntegerField(help_text="Auto-filled from patient birthday; editable")
    sex = models.CharField(max_length=1, choices=SEX_CHOICES)

    requesting_physician = models.ForeignKey(
        Doctor, on_delete=models.SET_NULL, null=True, blank=True, related_name="ua_results"
    )
    # What the clinic types and prints. `requesting_physician` is the old link to
    # the retired doctor list, kept so older backups still restore.
    physician_name = models.CharField("Requesting physician", max_length=150, blank=True)
    date_received = models.DateField()

    # Required result fields
    ph = models.CharField(max_length=20)
    sugar = models.CharField(max_length=50)
    protein = models.CharField(max_length=50)
    specific_gravity = models.CharField(max_length=20)
    pus_cells = models.CharField(max_length=50)
    red_blood_cells = models.CharField(max_length=50)
    mucous_thread = models.CharField(max_length=50, blank=True)
    epithelial_cells = models.CharField(max_length=50, blank=True)
    bacteria = models.CharField(max_length=50, blank=True)

    # Optional result fields
    uric_acid_crystals = models.CharField(max_length=50, blank=True)
    wbc_casts = models.CharField(max_length=50, blank=True)
    rbc_casts = models.CharField(max_length=50, blank=True)
    calcium_oxalate_crystals = models.CharField(max_length=50, blank=True)
    triple_phosphate_crystals = models.CharField(max_length=50, blank=True)
    amorphous_urates_crystals = models.CharField(max_length=50, blank=True)
    wbc_clumps = models.CharField(max_length=50, blank=True)
    ammonium_biurates = models.CharField(max_length=50, blank=True)
    hyaline_casts = models.CharField(max_length=50, blank=True)
    dysmorphic_rbcs = models.CharField(max_length=50, blank=True)

    # Flexible structure for clinic-specific extra parameters not in the fixed schema
    custom_fields = models.JSONField(default=dict, blank=True)

    generated_report = models.TextField(blank=True, help_text="Final formatted report text")
    pdf_path = models.CharField(max_length=500, blank=True)
    pdf_filename = models.CharField(max_length=255, blank=True)

    class Meta:
        ordering = ["-date_received", "-created_at"]

    def __str__(self):
        return f"UA - {self.patient.name} ({self.date_received})"
