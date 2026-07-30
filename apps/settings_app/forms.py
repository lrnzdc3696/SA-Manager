from django import forms
from .models import SystemSettings
from .crypto import encrypt_value


class SystemSettingsForm(forms.ModelForm):
    """
    The Groq API key is handled specially: the model stores it encrypted
    (`grok_api_key_encrypted`), but admins should just paste the plain key
    here. Leave it blank to keep whatever key is already saved.
    """
    groq_api_key = forms.CharField(
        label="Groq API Key",
        required=False,
        widget=forms.PasswordInput(render_value=False, attrs={
            "placeholder": "Paste your Groq API key here to set or replace it",
            "autocomplete": "off",
        }),
        help_text="Leave blank to keep the currently saved key unchanged.",
    )

    class Meta:
        model = SystemSettings
        fields = [
            "groq_model", "grok_prompt", "pdf_root_folder",
            "clinic_name", "clinic_address", "clinic_tel",
            "medtech_name", "medtech_license_no",
            "physician_name", "physician_license_no",
            "current_pedia_doctor", "current_adult_doctor",
        ]
        widgets = {
            "grok_prompt": forms.Textarea(attrs={"rows": 10}),
            "clinic_address": forms.Textarea(attrs={"rows": 2}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        from apps.accounts.models import Doctor
        active_doctors = Doctor.objects.filter(is_active=True)
        self.fields["current_pedia_doctor"].queryset = active_doctors
        self.fields["current_adult_doctor"].queryset = active_doctors
        self.fields["current_pedia_doctor"].required = False
        self.fields["current_adult_doctor"].required = False

    def save(self, commit=True):
        instance = super().save(commit=False)
        new_key = self.cleaned_data.get("groq_api_key", "").strip()
        if new_key:
            instance.grok_api_key_encrypted = encrypt_value(new_key)
        if commit:
            instance.save()
        return instance
