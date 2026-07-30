from django import forms
from django.contrib.auth.forms import UserCreationForm
from django.contrib.auth.models import User
from .models import Doctor


class DoctorForm(forms.ModelForm):
    class Meta:
        model = Doctor
        fields = ["name", "min_age", "max_age", "is_active"]
        widgets = {
            "max_age": forms.NumberInput(attrs={"placeholder": "Leave blank for 'and above'"}),
        }


class AdminUserCreationForm(UserCreationForm):
    """Creates a new Admin Mode account (is_staff=True set by the view)."""
    class Meta(UserCreationForm.Meta):
        model = User
        fields = ["username"]
