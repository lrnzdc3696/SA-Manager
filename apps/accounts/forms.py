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


class SignUpForm(UserCreationForm):
    """Open sign-up from the sign-in page. Always makes a Staff account."""

    class Meta(UserCreationForm.Meta):
        model = User
        fields = ["username"]

    def clean_username(self):
        name = super().clean_username()
        # Don't let a new account pass itself off as someone already in chat.
        if name and (name.lower() == "everyone" or User.objects.filter(first_name__iexact=name).exists()):
            raise forms.ValidationError("That name is already taken.")
        return name
