from django.core.management.base import BaseCommand
from apps.backups.services import create_backup_file
from apps.core.models import AuditLog


class Command(BaseCommand):
    help = (
        "Creates a backup the same way the 'Create Backup Now' button does. "
        "Intended to be run on a schedule (e.g. via Windows Task Scheduler) "
        "for automatic nightly backups."
    )

    def handle(self, *args, **options):
        record = create_backup_file(created_by="scheduled task")
        AuditLog.objects.create(user="scheduled task", action="create", module="Backup", details=record.filename)
        self.stdout.write(self.style.SUCCESS(f"Backup created: {record.filename} ({record.size_bytes} bytes)"))
