from datetime import timedelta

from django.utils import timezone

from apps.patients.models import Patient
from .models import BackupRecord

REMIND_EVERY = timedelta(days=7)


def backup_reminder(request):
    """True when there are records but no backup was downloaded this week."""
    recent = BackupRecord.objects.filter(downloaded_at__gte=timezone.now() - REMIND_EVERY)
    return {"backup_due": lambda: not recent.exists() and Patient.objects.exists()}
