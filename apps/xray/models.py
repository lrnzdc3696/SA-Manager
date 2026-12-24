from django.db import models
from apps.core.models import TimestampMixin, SoftDeleteMixin
from apps.patients.models import Patient


class XRayBatch(TimestampMixin, models.Model):
    """
    Groups the X-ray results created together in one "Parse & Save" action
    from the batch tool, so staff can look back at "everything I processed
    Tuesday morning" as a single unit instead of hunting through the full list.
    """
    notes = models.CharField(max_length=255, blank=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"Batch #{self.pk} ({self.created_at:%Y-%m-%d %H:%M})"


class XRayResult(TimestampMixin, SoftDeleteMixin, models.Model):
    SEX_CHOICES = [("M", "Male"), ("F", "Female")]
    STATUS_CHOICES = [("created", "Created"), ("printed", "Printed"), ("submitted", "Submitted")]

    status = models.CharField(max_length=10, choices=STATUS_CHOICES, default="created", db_index=True)

    patient = models.ForeignKey(
        Patient, on_delete=models.PROTECT, related_name="xray_results",
        null=True, blank=True,
        help_text="Left blank when the patient isn't in the system yet — link it later once they're encoded.",
    )
    batch = models.ForeignKey(
        XRayBatch, null=True, blank=True, on_delete=models.SET_NULL, related_name="results"
    )

    # "sname" per original spec (snapshot name at time of exam, kept distinct
    # from patient.name in case the patient's record is later corrected/edited)
    sname = models.CharField(max_length=255)
    age = models.PositiveIntegerField(help_text="Auto-filled from patient birthday; editable")
    sex = models.CharField(max_length=1, choices=SEX_CHOICES, blank=True)
    case_number = models.CharField(max_length=100, blank=True)

    date_of_exam = models.DateField()
    examination = models.CharField(max_length=255, help_text="e.g. Chest PA view")

    # Raw text entered by staff, corrected for grammar/formatting via Grok (no diagnosis)
    report = models.TextField()
    impression = models.TextField(blank=True)

    generated_report = models.TextField(blank=True, help_text="Final formatted report text")
    pdf_path = models.CharField(max_length=500, blank=True)
    pdf_filename = models.CharField(max_length=255, blank=True)

    class Meta:
        ordering = ["-date_of_exam", "-created_at"]

    def __str__(self):
        name = self.patient.name if self.patient else self.sname
        return f"X-Ray - {name} ({self.date_of_exam})"


class XRayShortcut(TimestampMixin, models.Model):
    """e.g. 'Normal Chest' -> full boilerplate finding text."""
    label = models.CharField(max_length=150, unique=True)
    output_text = models.TextField()

    class Meta:
        ordering = ["label"]

    def __str__(self):
        return self.label


class Abbreviation(TimestampMixin, models.Model):
    """e.g. 'PTB' -> 'Pulmonary Tuberculosis'."""
    short_form = models.CharField(max_length=50, unique=True)
    long_form = models.CharField(max_length=255)

    class Meta:
        ordering = ["short_form"]

    def __str__(self):
        return f"{self.short_form} -> {self.long_form}"
