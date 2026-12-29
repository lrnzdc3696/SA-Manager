import hashlib
import secrets

from django.db import models


class ApiKey(models.Model):
    """A key another app uses to reach SA Manager. Only its hash is stored."""
    name = models.CharField("App name", max_length=100)
    prefix = models.CharField(max_length=12)
    key_hash = models.CharField(max_length=64, unique=True)
    can_lookup = models.BooleanField("Look up patients (code, name, birthday)", default=True)
    can_details = models.BooleanField("Also send sex, contact number and address", default=False)
    is_active = models.BooleanField("Active", default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    last_used_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["name", "pk"]

    @staticmethod
    def hash(raw):
        return hashlib.sha256(raw.encode()).hexdigest()

    def set_new_key(self):
        """Gives this entry a new secret and returns it. It can't be read again."""
        raw = "sam_" + secrets.token_urlsafe(32)
        self.prefix, self.key_hash = raw[:12], self.hash(raw)
        return raw
