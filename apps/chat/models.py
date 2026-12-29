from django.conf import settings
from django.db import models


class Message(models.Model):
    # "team", "dm:<id>:<id>" (lower id first) or "lookup:<id>" (private patient search)
    channel = models.CharField(max_length=40, db_index=True)
    sender = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+")
    body = models.TextField(blank=True)
    file = models.FileField(upload_to="chat/%Y/%m", blank=True)
    file_name = models.CharField(max_length=255, blank=True)
    file_size = models.PositiveIntegerField(default=0)
    is_image = models.BooleanField(default=False)
    # An automatic patient reply; `patient` is set so copying it is recorded.
    is_bot = models.BooleanField(default=False)
    patient = models.ForeignKey("patients.Patient", null=True, blank=True,
                                on_delete=models.SET_NULL, related_name="+")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["pk"]


class ReadState(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="+")
    channel = models.CharField(max_length=40)
    last_id = models.BigIntegerField(default=0)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["user", "channel"], name="one_read_state_per_channel")]
