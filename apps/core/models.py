from django.db import models
from django.utils import timezone


class TimestampMixin(models.Model):
    """Adds created_at / updated_at to any model."""
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        abstract = True


class SoftDeleteQuerySet(models.QuerySet):
    def alive(self):
        return self.filter(is_deleted=False)

    def trashed(self):
        return self.filter(is_deleted=True)


class SoftDeleteManager(models.Manager):
    """Default manager hides trashed records. Use `all_objects` to see everything."""

    def get_queryset(self):
        return SoftDeleteQuerySet(self.model, using=self._db).alive()


class SoftDeleteMixin(models.Model):
    """
    Adds soft-delete behavior required by the Trash System spec:
    records are never hard-deleted by staff — only marked is_deleted=True.
    Permanent deletion is a separate, explicit, admin-only action.
    """
    is_deleted = models.BooleanField(default=False)
    deleted_at = models.DateTimeField(null=True, blank=True)

    objects = SoftDeleteManager()      # excludes trashed records by default
    all_objects = models.Manager()     # includes everything, for trash views

    class Meta:
        abstract = True

    def soft_delete(self):
        self.is_deleted = True
        self.deleted_at = timezone.now()
        self.save(update_fields=["is_deleted", "deleted_at"])

    def restore(self):
        self.is_deleted = False
        self.deleted_at = None
        self.save(update_fields=["is_deleted", "deleted_at"])


class AuditLog(models.Model):
    """
    Tracks sensitive actions (deletes, restores, permanent deletes, settings
    changes, doctor/user management, backups) per the original spec's
    "Activity History" / "future audit log access" requirement.

    Deliberately lightweight: not every read/view is logged, just actions
    that change or remove data, since that's what "who did this and when"
    questions are actually about.
    """
    user = models.CharField(max_length=150, blank=True, help_text="Username, or 'staff' if unauthenticated")
    action = models.CharField(max_length=100, help_text="e.g. delete, restore, permanent_delete, update")
    module = models.CharField(max_length=100, help_text="e.g. Patient, UAResult, XRayResult, Settings")
    details = models.CharField(max_length=500, blank=True)
    timestamp = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-timestamp"]

    def __str__(self):
        return f"{self.timestamp:%Y-%m-%d %H:%M} — {self.user or 'staff'} {self.action} {self.module}"


def log_action(request, action, module, details=""):
    """Convenience helper called from views right after a sensitive action succeeds."""
    username = request.user.username if getattr(request, "user", None) and request.user.is_authenticated else "staff"
    AuditLog.objects.create(user=username, action=action, module=module, details=details)
