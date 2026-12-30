from django import forms
from django.contrib.auth.forms import UserCreationForm
from django.contrib.auth.models import User

from .avatars import MAX_MB, make_square_png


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
        if name and name_is_taken(name):
            raise forms.ValidationError("That name is already taken.")
        return name


RESERVED_NAMES = {"everyone", "sa alvarez staff", "sa manager"}


def name_is_taken(name, user=None):
    others = User.objects.exclude(pk=user.pk) if user else User.objects.all()
    return (name.strip().lower() in RESERVED_NAMES
            or others.filter(username__iexact=name).exists()
            or others.filter(first_name__iexact=name).exists())


class ProfileForm(forms.Form):
    display_name = forms.CharField(max_length=40, required=False, label="Display name (shown in chat)")
    photo = forms.FileField(required=False, label="Profile picture",
                            widget=forms.FileInput(attrs={"accept": "image/png,image/jpeg,image/gif,image/webp"}))
    remove_photo = forms.BooleanField(required=False, label="Remove my picture")

    def __init__(self, user, *args, **kwargs):
        self.user = user
        kwargs.setdefault("initial", {"display_name": user.first_name})
        super().__init__(*args, **kwargs)

    def clean_display_name(self):
        name = self.cleaned_data["display_name"].strip()
        if name and name_is_taken(name, self.user):
            raise forms.ValidationError("Someone else is already using that name.")
        return name

    def clean_photo(self):
        upload = self.cleaned_data.get("photo")
        if not upload:
            return None
        picture = make_square_png(upload) if upload.size <= MAX_MB * 1024 * 1024 else None
        if not picture:
            raise forms.ValidationError(f"Choose a PNG, JPG, GIF or WEBP picture up to {MAX_MB} MB.")
        return picture
