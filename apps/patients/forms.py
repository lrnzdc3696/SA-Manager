from django import forms
from .models import Patient


class PatientForm(forms.ModelForm):
    class Meta:
        model = Patient
        # Order matches the requested data-entry flow: name, code, birthday, sex
        # first (fastest fields to fill via Tab), then the rest.
        fields = [
            "name", "code", "birthday", "sex",
            "civil_status", "contact_number", "address",
            "email_address", "occupation", "file_status",
        ]
        widgets = {
            "birthday": forms.DateInput(attrs={"type": "date"}),
            "address": forms.Textarea(attrs={"rows": 2}),
        }

    def clean_code(self):
        code = self.cleaned_data["code"]
        qs = Patient.all_objects.filter(code=code)
        if self.instance.pk:
            qs = qs.exclude(pk=self.instance.pk)
        if qs.exists():
            raise forms.ValidationError(f"Patient code {code} is already in use.")
        return code
