from django.db import models
from apps.core.models import TimestampMixin


DEFAULT_PARSING_PROMPT = r"""You are a medical report parser and corrector for a radiology/x-ray clinic.

The input may contain ONE or MULTIPLE patients.

The input has two sections:
1. A HEADER LIST at the top: lines like "16632 Lastname,Firstname Age/Sex Examination Reason"
2. REPORT BLOCKS below: each block starts with a (possibly misspelled) last name, followed by findings and impression.

IMPORTANT RULES:
- Match each report block to the correct patient in the header list by fuzzy-matching the last name (allow for misspellings)
- ALWAYS use the name from the HEADER LIST (not the misspelled name in the report block)
- Use the date from the header if present (e.g. "3/9/2026"), formatted as "MM/DD/YYYY" (e.g. "03/09/2026")
- If no date is in the header, use today's date in MM/DD/YYYY format

Common abbreviation corrections:
- "lf" = "lung field"
- "Hne" = "Heart is not enlarged"
- "Dsi" = "Diaphragm and sinuses are intact"
- "Cxr" = "CHEST PA VIEW"
- "CXR" = "CHEST PA VIEW"
- "CXR PA/LAT" = "CHEST PA/LAT VIEW"
- "rt" or "rtupper" = "right upper"
- "PTB" = "Pulmonary Tuberculosis"
- "DOB" = "difficulty of breathing"
- "Normal chest" or "normal chest" = expand to EXACTLY:
    report: "Both lungs are clear.\nHeart is not enlarged.\nDiaphragm and sinuses are intact."
    impression: "Essentially normal chest."
- "Normal LSS" or "normal lss" = expand to EXACTLY:
    report: "The intervertebral disc spaces and pedicles are intact.\nThe body heights are maintained.\nNo osseous changes nor definite radiologic evidence of fracture."
    impression: "Normal lumbosacral study"
- Fix ALL spelling errors in medical terms
- Each finding should be a complete, properly punctuated sentence

Return ONLY a JSON array (even for a single patient). Each element must have these exact fields:
{
  "case_no": "case number from header",
  "name": "LASTNAME, FIRSTNAME in uppercase from the HEADER LIST",
  "age": "age as number only, e.g. 55",
  "sex": "M or F",
  "date_of_exam": "date in MM/DD/YYYY format",
  "examination": "type of examination in uppercase",
  "report": "corrected report text with each finding on its own line separated by \n",
  "impression": "corrected impression text with each diagnosis on its own line separated by \n. Empty string if none."
}

Do not include any explanation. Return ONLY the JSON array."""


class SystemSettings(TimestampMixin, models.Model):
    """
    Singleton settings row (enforced via pk=1 in save()).
    Admin-only: Groq API key/prompt, PDF folder location.
    The API key is stored via Django's SECRET_KEY-based encryption helper
    (see apps.settings_app.crypto) rather than in plaintext.

    NOTE: field names say "grok_*" (matching the original spec wording), but
    the actual integration is with Groq (api.groq.com),
    not xAI's Grok — confirmed against the clinic's working reference tool.
    Kept the field names as-is to avoid a pointless rename migration.
    """
    grok_api_key_encrypted = models.TextField(blank=True)
    groq_model = models.CharField(max_length=100, default="openai/gpt-oss-120b")
    grok_prompt = models.TextField(default=DEFAULT_PARSING_PROMPT)
    pdf_root_folder = models.CharField(max_length=500, default=r"C:\SA-System\Reports")
    theme = models.CharField(max_length=20, default="light")

    # Letterhead / signature block used on generated UA and X-ray PDF reports.
    # Defaults below match the clinic's current template; admin-editable so
    # this isn't hardcoded if the clinic details ever change.
    clinic_name = models.CharField(max_length=255, default="S.A. ALVAREZ MEDICAL CLINIC")
    clinic_address = models.CharField(
        max_length=500,
        default="#6 Azucena St., DE Castro Subdivision, Brgy. Sta. Lucia, Pasig City",
    )
    clinic_tel = models.CharField(max_length=50, default="8664-9614")
    medtech_name = models.CharField(max_length=150, default="Cristine Anne A. Alvarez, RMT")
    medtech_license_no = models.CharField(max_length=50, default="0107229")
    physician_name = models.CharField(max_length=150, default="Salome A. Alvarez, MD")
    physician_license_no = models.CharField(max_length=50, default="78508")

    # Quick override for the day-to-day "who's on duty" case: if set, these
    # take priority over the Doctor age-range table for UA auto-assignment.
    # Pedia = age 17 and below, Adult = age 18 and up (matches the original
    # age-threshold rule). Leave either blank to fall back to the age-range
    # table (see apps.accounts.models.Doctor.for_age).
    current_pedia_doctor = models.ForeignKey(
        "accounts.Doctor", null=True, blank=True, on_delete=models.SET_NULL,
        related_name="+", verbose_name="Current Doctor for Pedia (age 17 and below)",
    )
    current_adult_doctor = models.ForeignKey(
        "accounts.Doctor", null=True, blank=True, on_delete=models.SET_NULL,
        related_name="+", verbose_name="Current Doctor for Adult (age 18 and up)",
    )

    def save(self, *args, **kwargs):
        self.pk = 1
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        pass  # singleton row is never deleted

    @classmethod
    def load(cls):
        obj, _ = cls.objects.get_or_create(pk=1)
        return obj

    def doctor_for_age(self, age):
        """
        Resolves which Doctor should auto-fill on a new UA result for a given
        age. The explicit "current doctor" settings win when set (the
        day-to-day override for whoever's on duty); otherwise falls back to
        the flexible Doctor age-range table.
        """
        from apps.accounts.models import Doctor

        if age is not None:
            if age <= 17 and self.current_pedia_doctor and self.current_pedia_doctor.is_active:
                return self.current_pedia_doctor
            if age >= 18 and self.current_adult_doctor and self.current_adult_doctor.is_active:
                return self.current_adult_doctor
        return Doctor.for_age(age) if age is not None else None
