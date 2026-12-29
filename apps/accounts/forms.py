from django import forms
from django.contrib.auth.forms import UserCreationForm
from django.contrib.auth.models import User


class UserCreateForm(UserCreationForm):
    ROLES = [("staff", "Staff: chat and everyday use"), ("admin", "Admin: also manages the system")]
    role = forms.ChoiceField(choices=ROLES, initial="staff")

    class Meta(UserCreationForm.Meta):
        model = User
        fields = ["username", "first_name"]
        labels = {"first_name": "Display name (shown in chat)"}
