from django import forms
from .models import XRayResult, XRayShortcut, Abbreviation


class XRayShortcutForm(forms.ModelForm):
    class Meta:
        model = XRayShortcut
        fields = ["label", "output_text"]
        widgets = {"output_text": forms.Textarea(attrs={"rows": 4})}


class AbbreviationForm(forms.ModelForm):
    class Meta:
        model = Abbreviation
        fields = ["short_form", "long_form"]


class XRayResultForm(forms.ModelForm):
    # Optional patient search/link, same pattern as UA — lets staff link (or
    # re-link) a result to a Patient record once one exists, without forcing
    # it at save time.
    patient_search = forms.CharField(
        label="Patient", required=False,
        widget=forms.TextInput(attrs={
            "placeholder": "Type a patient name or code to link (leave blank to keep unlinked)...",
            "autocomplete": "off",
            "id": "xray-patient-search",
        }),
    )

    class Meta:
        model = XRayResult
        fields = [
            "patient", "sname", "age", "sex", "case_number", "date_of_exam",
            "examination", "report", "impression", "status",
        ]
        widgets = {
            "patient": forms.HiddenInput(),
            "date_of_exam": forms.DateInput(attrs={"type": "date"}),
            "report": forms.Textarea(attrs={"rows": 6}),
            "impression": forms.Textarea(attrs={"rows": 4}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if self.instance and self.instance.pk and self.instance.patient:
            self.fields["patient_search"].initial = f"{self.instance.patient.code} - {self.instance.patient.name}"
