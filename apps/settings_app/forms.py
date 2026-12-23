from django import forms
from .models import SystemSettings
from .crypto import encrypt_value


class GeneralSettingsForm(forms.ModelForm):
    """Everyday clinic settings, open to everyone using the app."""

    class Meta:
        model = SystemSettings
        fields = [
            "clinic_name", "clinic_address", "clinic_tel",
            "medtech_name", "medtech_license_no",
            "physician_name", "physician_license_no",
            "current_pedia_doctor", "current_adult_doctor",
        ]
        widgets = {"clinic_address": forms.Textarea(attrs={"rows": 2})}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        from apps.accounts.models import Doctor
        active_doctors = Doctor.objects.filter(is_active=True)
        for name in ("current_pedia_doctor", "current_adult_doctor"):
            self.fields[name].queryset = active_doctors
            self.fields[name].required = False


class AdvancedSettingsForm(forms.ModelForm):
    """
    Admin-only configuration. The Groq API key is stored encrypted
    (`grok_api_key_encrypted`); admins paste the plain key here and leave it
    blank to keep the one already saved.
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
        fields = ["groq_model", "grok_prompt", "pdf_root_folder"]
        labels = {"groq_model": "Model", "grok_prompt": "Parsing prompt", "pdf_root_folder": "PDF folder"}
        widgets = {"grok_prompt": forms.Textarea(attrs={"rows": 18})}

    def save(self, commit=True):
        instance = super().save(commit=False)
        new_key = self.cleaned_data.get("groq_api_key", "").strip()
        if new_key:
            instance.grok_api_key_encrypted = encrypt_value(new_key)
        if commit:
            instance.save()
        return instance
