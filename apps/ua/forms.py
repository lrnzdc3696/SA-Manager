from django import forms
from django.utils import timezone
from apps.patients.models import Patient
from apps.settings_app.models import SystemSettings
from .models import UAResult

PH_CHOICES = [(v, v) for v in ["5.0", "6.0", "6.5", "7.0", "7.5", "8.0", "8.5"]]
SUGAR_PROTEIN_CHOICES = [(v, v) for v in ["Negative", "Trace", "+1", "+2", "+3", "+4"]]
SPECIFIC_GRAVITY_CHOICES = [(f"1.{i:03d}", f"1.{i:03d}") for i in range(0, 31, 5)]  # 1.000..1.030
CELL_DESCRIPTOR_CHOICES = [
    (v, v) for v in ["None", "Rare", "Few", "Moderate", "Many", "Occasionally"]
]

# Optional findings shown below Bacteria on both the form and the printed report.
OPTIONAL_FIELDS = [
    "uric_acid_crystals", "wbc_casts", "rbc_casts", "calcium_oxalate_crystals",
    "triple_phosphate_crystals", "amorphous_urates_crystals", "wbc_clumps",
    "ammonium_biurates", "hyaline_casts", "dysmorphic_rbcs",
]


def physician_names():
    """Names already typed on results, offered as suggestions."""
    return list(UAResult.objects.exclude(physician_name="").values_list("physician_name", flat=True)
                .order_by("physician_name").distinct())


class UAResultForm(forms.ModelForm):
    # Free-typed patient search box — NOT a model field. JS resolves this to
    # a real Patient via the autocomplete API and fills `patient` (hidden).
    # Optional: some UA results come in before the patient is even encoded in
    # the system yet — those save with patient left blank and show up under
    # "Unlinked Results" until someone links them later.
    patient_search = forms.CharField(
        label="Patient", required=False,
        widget=forms.TextInput(attrs={
            "placeholder": "Type a patient name or code (leave blank if not yet encoded)...",
            "autocomplete": "off",
            "id": "patient-search",
        }),
    )

    @property
    def known_physicians(self):
        return physician_names()

    class Meta:
        model = UAResult
        fields = [
            "patient", "name", "age", "sex", "physician_name", "date_received",
            "ph", "sugar", "protein", "specific_gravity", "pus_cells",
            "red_blood_cells", "mucous_thread", "epithelial_cells", "bacteria",
            "uric_acid_crystals", "wbc_casts", "rbc_casts", "calcium_oxalate_crystals",
            "triple_phosphate_crystals", "amorphous_urates_crystals", "wbc_clumps",
            "ammonium_biurates", "hyaline_casts", "dysmorphic_rbcs",
        ]
        widgets = {
            "patient": forms.HiddenInput(),
            "physician_name": forms.TextInput(attrs={"list": "physician-names", "autocomplete": "off"}),
            "date_received": forms.DateInput(attrs={"type": "date"}),
            "ph": forms.Select(choices=PH_CHOICES),
            "sugar": forms.Select(choices=SUGAR_PROTEIN_CHOICES),
            "protein": forms.Select(choices=SUGAR_PROTEIN_CHOICES),
            "specific_gravity": forms.Select(choices=SPECIFIC_GRAVITY_CHOICES),
            # Pus Cells / Red Blood Cells stay free-text (values like "TNTC" happen),
            # but preload the common "int-int/HPF" pattern so staff just fills in numbers.
            "pus_cells": forms.TextInput(attrs={"placeholder": "e.g. 0-3/HPF"}),
            "red_blood_cells": forms.TextInput(attrs={"placeholder": "e.g. 0-3/HPF"}),
            "mucous_thread": forms.Select(choices=CELL_DESCRIPTOR_CHOICES),
            "epithelial_cells": forms.Select(choices=CELL_DESCRIPTOR_CHOICES),
            "bacteria": forms.Select(choices=CELL_DESCRIPTOR_CHOICES),
        }

    def __init__(self, *args, **kwargs):
        initial_patient = kwargs.pop("initial_patient", None)
        super().__init__(*args, **kwargs)
        self.fields["date_received"].initial = timezone.localdate()
        self.fields["pus_cells"].initial = "-/HPF"
        self.fields["red_blood_cells"].initial = "-/HPF"

        # Optional fields are all free-text and not required.
        for name in OPTIONAL_FIELDS:
            self.fields[name].required = False

        if initial_patient:
            self.fields["patient"].initial = initial_patient.pk
            self.fields["patient_search"].initial = f"{initial_patient.code} - {initial_patient.name}"
            self.fields["name"].initial = initial_patient.name
            self.fields["sex"].initial = initial_patient.sex
            if initial_patient.age is not None:
                self.fields["age"].initial = initial_patient.age
                self.fields["physician_name"].initial = SystemSettings.load().doctor_for_age(initial_patient.age)
        elif self.instance and self.instance.pk and self.instance.patient:
            self.fields["patient_search"].initial = f"{self.instance.patient.code} - {self.instance.patient.name}"
