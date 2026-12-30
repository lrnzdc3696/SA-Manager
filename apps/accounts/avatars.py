"""Profile pictures: cropped to a small square PNG, shown to signed-in people only."""
import io
import uuid

from django.core.files.base import ContentFile
from django.urls import reverse
from PIL import Image, ImageOps

from .models import Profile

SIZE = 256
MAX_MB = 8


def avatar_url(user):
    """The picture's address, or "" so the page shows the person's initial."""
    profile = getattr(user, "profile", None)
    if not (profile and profile.photo):
        return ""
    # The file name in the query makes browsers fetch a changed picture.
    return f"{reverse('accounts:avatar', args=[user.pk])}?v={profile.photo.name[-12:-4]}"


def make_square_png(upload):
    """Returns the resized picture, or None if the upload isn't a usable image."""
    try:
        with Image.open(upload) as picture:
            if picture.format not in ("PNG", "JPEG", "GIF", "WEBP"):
                return None
            square = ImageOps.fit(ImageOps.exif_transpose(picture).convert("RGB"), (SIZE, SIZE))
    except Exception:  # noqa: BLE001 - damaged, huge or not a picture
        return None
    buffer = io.BytesIO()
    square.save(buffer, "PNG")
    return ContentFile(buffer.getvalue(), name=f"{uuid.uuid4().hex}.png")


def set_photo(user, content):
    """content=None removes the picture."""
    profile, _ = Profile.objects.get_or_create(user=user)
    if profile.photo:
        profile.photo.delete(save=False)
    if content:
        profile.photo.save(content.name, content, save=False)
    profile.save()
    user.profile = profile
