from datetime import date
from django.core.validators import RegexValidator
from django.db import models
from django.utils import timezone
from apps.core.models import TimestampMixin, SoftDeleteMixin

digits_only_validator = RegexValidator(
    regex=r"^\d*$",
    message="Contact number must contain digits only.",
)


class Patient(TimestampMixin, SoftDeleteMixin, models.Model):
    SEX_CHOICES = [("M", "Male"), ("F", "Female")]
    CIVIL_STATUS_CHOICES = [
        ("single", "Single"),
        ("married", "Married"),
        ("widowed", "Widowed"),
        ("separated", "Separated"),
    ]
    # Manually entered by staff, not auto-generated (per spec: e.g. 260, 4650)
    # Required.
    # Unique among active patients only (see Meta): a record sitting in Trash
    # must not block its code from being used again.
    code = models.IntegerField(db_index=True)
    # Required.
    name = models.CharField(max_length=255, db_index=True)

    # Everything below is optional — per feedback, only name + code are required
    # at the point of registration; the rest can be filled in later.
    birthday = models.DateField(null=True, blank=True)
    address = models.CharField(max_length=500, blank=True)
    email_address = models.EmailField(blank=True)
    occupation = models.CharField(max_length=150, blank=True)
    contact_number = models.CharField(
        max_length=30, blank=True, validators=[digits_only_validator]
    )
    sex = models.CharField(max_length=1, choices=SEX_CHOICES, blank=True)
    civil_status = models.CharField(max_length=20, choices=CIVIL_STATUS_CHOICES, blank=True)
    date_registered = models.DateField(auto_now_add=True)

    class Meta:
        ordering = ["code"]
        constraints = [
            models.UniqueConstraint(
                fields=["code"], condition=models.Q(is_deleted=False),
                name="unique_active_patient_code",
            )
        ]

    def __str__(self):
        return f"{self.code} - {self.name}"

    @property
    def age(self):
        """Computed on the fly from birthday. Returns None if birthday isn't set."""
        if not self.birthday:
            return None
        today = date.today()
        b = self.birthday
        return today.year - b.year - ((today.month, today.day) < (b.month, b.day))


class RecordPull(models.Model):
    """One time a record was pulled out: its Copy button, or an API request."""
    SOURCES = [("copy", "Copy button"), ("api", "API request")]

    patient = models.ForeignKey(Patient, on_delete=models.CASCADE, related_name="pulls")
    at = models.DateTimeField(default=timezone.now, db_index=True)
    source = models.CharField(max_length=10, choices=SOURCES)
    by = models.CharField(max_length=150, blank=True)

    class Meta:
        ordering = ["-at", "-pk"]
