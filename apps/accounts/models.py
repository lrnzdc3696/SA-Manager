from django.db import models
from apps.core.models import TimestampMixin


class Doctor(TimestampMixin, models.Model):
    """
    Requesting physicians used to auto-assign UA reports by patient age.
    Admin-manageable (per clarification), replacing the hardcoded
    "Doctor A / Doctor B" placeholders from the original spec.

    Age ranges are inclusive. If a patient's age doesn't fall into any
    doctor's range, the UA form simply leaves the field blank for manual entry.
    """
    name = models.CharField(max_length=150)
    min_age = models.PositiveIntegerField(help_text="Inclusive lower bound, e.g. 0")
    max_age = models.PositiveIntegerField(
        null=True, blank=True,
        help_text="Inclusive upper bound. Leave blank for 'and above'."
    )
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ["min_age"]

    def __str__(self):
        if self.max_age is None:
            return f"{self.name} ({self.min_age}+)"
        return f"{self.name} ({self.min_age}-{self.max_age})"

    def matches_age(self, age: int) -> bool:
        if age < self.min_age:
            return False
        if self.max_age is not None and age > self.max_age:
            return False
        return True

    @classmethod
    def for_age(cls, age: int):
        """Returns the first active doctor whose range matches the given age, or None."""
        for doctor in cls.objects.filter(is_active=True).order_by("min_age"):
            if doctor.matches_age(age):
                return doctor
        return None


class Profile(models.Model):
    """Optional extras for a login account."""
    user = models.OneToOneField("auth.User", on_delete=models.CASCADE, related_name="profile")
    photo = models.FileField(upload_to="avatars/", blank=True)

    def __str__(self):
        return f"Profile of {self.user}"
