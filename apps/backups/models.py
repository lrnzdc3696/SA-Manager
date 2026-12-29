from django.db import models
from apps.core.models import TimestampMixin


class BackupRecord(TimestampMixin, models.Model):
    """
    Tracks each backup created via the Backup System (Staff Settings).
    The actual backup file is a .zip containing a full DB dump (JSON fixture
    or pg_dump, depending on engine) plus the media/reports folder, so it's
    transferable to another computer as a single file.
    """
    filename = models.CharField(max_length=255)
    file_path = models.CharField(max_length=500)
    size_bytes = models.BigIntegerField(default=0)
    created_by = models.CharField(max_length=150, blank=True, help_text="Admin username, or 'staff'")
    notes = models.CharField(max_length=255, blank=True)
    downloaded_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.filename} ({self.created_at:%Y-%m-%d %H:%M})"
