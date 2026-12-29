import json
import os
import tempfile
import zipfile

from django.conf import settings
from django.contrib import messages
from django.core import management
from django.http import HttpResponse
from django.shortcuts import render, redirect, get_object_or_404
from django.utils import timezone
from django.views.decorators.http import require_POST

from .models import BackupRecord
from .services import create_backup_file, BACKUP_APPS
from apps.core.models import log_action
from apps.settings_app.models import SystemSettings
from apps.ua.models import UAResult


# Set on the admin-only AI & System page, so a restore without login keeps them.
ADMIN_ONLY_SETTINGS = ["grok_api_key_encrypted", "groq_model", "grok_prompt", "pdf_root_folder"]


class RestoreRefused(Exception):
    pass


def _limit_to_clinic_data(data_json):
    """
    Anyone can restore a backup, so without an admin login the file may only
    contain clinic records (never user accounts) and cannot change the
    admin-only settings.
    """
    objects = json.loads(data_json)
    current = SystemSettings.load()
    for obj in objects:
        label = str(obj.get("model", "")).lower()
        if label not in BACKUP_APPS:
            raise RestoreRefused(
                f"This file contains '{label}' data. Log in as admin to restore it."
            )
        if label == "settings_app.systemsettings":
            for field in ADMIN_ONLY_SETTINGS:
                obj["fields"][field] = getattr(current, field)
    return json.dumps(objects)


def _keep_newer_settings(data_json):
    """An older backup has no value for newer settings; keep the current ones."""
    objects = json.loads(data_json)
    current = SystemSettings.load()
    for obj in objects:
        if str(obj.get("model", "")).lower() == "settings_app.systemsettings":
            for field in SystemSettings._meta.concrete_fields:
                if not field.primary_key and not field.is_relation:
                    obj["fields"].setdefault(field.name, field.value_to_string(current))
    return json.dumps(objects)


def _fill_physician_names():
    for row in UAResult.all_objects.filter(physician_name="", requesting_physician__isnull=False):
        row.physician_name = row.requesting_physician.name
        row.save(update_fields=["physician_name"])


def backup_list(request):
    backups = BackupRecord.objects.all()
    return render(request, "backups/list.html", {"backups": backups})


def backup_create(request):
    if request.method != "POST":
        return redirect("backups:list")

    created_by = request.user.username if request.user.is_authenticated else "staff"
    record = create_backup_file(created_by=created_by)
    log_action(request, "create", "Backup", record.filename)
    messages.success(request, f"Backup created: {record.filename}")
    return redirect("backups:list")


def _download(record):
    with open(record.file_path, "rb") as f:
        response = HttpResponse(f.read(), content_type="application/zip")
    response["Content-Disposition"] = f'attachment; filename="{record.filename}"'
    record.downloaded_at = timezone.now()
    record.save(update_fields=["downloaded_at"])
    return response


@require_POST
def backup_download_now(request):
    """The reminder's button: make a fresh backup and hand it straight over."""
    created_by = request.user.username if request.user.is_authenticated else "staff"
    record = create_backup_file(created_by=created_by)
    log_action(request, "create", "Backup", record.filename)
    return _download(record)


def backup_download(request, pk):
    record = get_object_or_404(BackupRecord, pk=pk)
    try:
        return _download(record)
    except OSError:
        messages.error(request, "That backup file is missing from disk.")
        return redirect("backups:list")


def backup_restore(request):
    """
    Loads a previously-downloaded backup .zip back into the database.
    This is additive/overwriting by primary key (Django's loaddata semantics)
    — records already in the database that aren't in the backup are left
    alone; it's not a full wipe-and-replace.
    """
    if request.method == "POST" and request.FILES.get("backup_file"):
        uploaded = request.FILES["backup_file"]
        tmp_path = None
        try:
            with zipfile.ZipFile(uploaded) as zf:
                with zf.open("data.json") as jf:
                    data_json = jf.read().decode("utf-8")
                if not request.is_admin_mode:
                    data_json = _limit_to_clinic_data(data_json)
                data_json = _keep_newer_settings(data_json)

                reports_root = os.path.realpath(os.path.join(settings.MEDIA_ROOT, "reports"))
                for name in zf.namelist():
                    if name.startswith("reports/") and not name.endswith("/"):
                        target = os.path.realpath(os.path.join(settings.MEDIA_ROOT, name))
                        # A crafted zip must not write outside the reports folder.
                        if not target.startswith(reports_root + os.sep):
                            continue
                        os.makedirs(os.path.dirname(target), exist_ok=True)
                        with zf.open(name) as src, open(target, "wb") as dst:
                            dst.write(src.read())

            with tempfile.NamedTemporaryFile(mode="w", suffix=".json", delete=False, encoding="utf-8") as tmp:
                tmp.write(data_json)
                tmp_path = tmp.name

            # ignorenonexistent: older backups still carry fields that have since
            # been removed from the models; skip those instead of failing.
            management.call_command("loaddata", tmp_path, ignorenonexistent=True)
            _fill_physician_names()
            log_action(request, "restore", "Backup", uploaded.name)
            messages.success(request, "Backup restored successfully.")
        except RestoreRefused as exc:
            messages.error(request, str(exc))
        except (zipfile.BadZipFile, KeyError) as exc:
            messages.error(request, f"That doesn't look like a valid SA Systems backup file: {exc}")
        except Exception as exc:  # noqa: BLE001 — surface any restore failure clearly, don't crash
            messages.error(request, f"Restore failed: {exc}")
        finally:
            if tmp_path and os.path.exists(tmp_path):
                os.unlink(tmp_path)

    return redirect("backups:list")
