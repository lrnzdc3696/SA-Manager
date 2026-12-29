import io
import os
import zipfile

from django.conf import settings
from django.core import management
from django.utils import timezone

from .models import BackupRecord

# Everything that counts as "important patient information" per the spec —
# excludes Django's own auth/session/contenttype tables, which don't need
# to travel with a clinic data backup.
BACKUP_APPS = [
    "accounts.doctor",
    "patients.patient",
    "patients.recordpull",
    "ua.uaresult",
    "xray.xraybatch",
    "xray.xrayresult",
    "xray.xrayshortcut",
    "xray.abbreviation",
    "settings_app.systemsettings",
]


def backups_dir():
    path = os.path.join(settings.MEDIA_ROOT, "backups")
    os.makedirs(path, exist_ok=True)
    return path


def create_backup_file(created_by="staff"):
    """
    Builds a .zip containing a full data dump (data.json) plus every
    generated PDF report, and logs it as a BackupRecord. Used by both the
    "Create Backup Now" button and the scheduled `create_backup` management
    command (for Windows Task Scheduler).
    """
    buffer = io.StringIO()
    management.call_command("dumpdata", *BACKUP_APPS, indent=2, stdout=buffer)
    data_json = buffer.getvalue()

    zip_buffer = io.BytesIO()
    with zipfile.ZipFile(zip_buffer, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("data.json", data_json)
        reports_root = os.path.join(settings.MEDIA_ROOT, "reports")
        if os.path.isdir(reports_root):
            for root, _dirs, files in os.walk(reports_root):
                for fname in files:
                    full_path = os.path.join(root, fname)
                    arcname = os.path.join("reports", os.path.relpath(full_path, reports_root))
                    zf.write(full_path, arcname)

    filename = f"sa_systems_backup_{timezone.now():%Y%m%d_%H%M%S}.zip"
    filepath = os.path.join(backups_dir(), filename)
    with open(filepath, "wb") as f:
        f.write(zip_buffer.getvalue())

    record = BackupRecord.objects.create(
        filename=filename,
        file_path=filepath,
        size_bytes=os.path.getsize(filepath),
        created_by=created_by,
    )
    return record
