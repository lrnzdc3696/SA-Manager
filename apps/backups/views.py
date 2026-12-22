import os
import tempfile
import zipfile

from django.conf import settings
from django.contrib import messages
from django.core import management
from django.http import HttpResponse
from django.shortcuts import render, redirect, get_object_or_404

from .models import BackupRecord
from .services import create_backup_file
from apps.core.models import log_action
from apps.accounts.decorators import admin_required


@admin_required
def backup_list(request):
    backups = BackupRecord.objects.all()
    return render(request, "backups/list.html", {"backups": backups})


@admin_required
def backup_create(request):
    if request.method != "POST":
        return redirect("backups:list")

    created_by = request.user.username if request.user.is_authenticated else "staff"
    record = create_backup_file(created_by=created_by)
    log_action(request, "create", "Backup", record.filename)
    messages.success(request, f"Backup created: {record.filename}")
    return redirect("backups:list")


@admin_required
def backup_download(request, pk):
    record = get_object_or_404(BackupRecord, pk=pk)
    try:
        with open(record.file_path, "rb") as f:
            response = HttpResponse(f.read(), content_type="application/zip")
            response["Content-Disposition"] = f'attachment; filename="{record.filename}"'
            return response
    except OSError:
        messages.error(request, "That backup file is missing from disk.")
        return redirect("backups:list")


@admin_required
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

                reports_root = os.path.join(settings.MEDIA_ROOT, "reports")
                for name in zf.namelist():
                    if name.startswith("reports/") and not name.endswith("/"):
                        target = os.path.join(settings.MEDIA_ROOT, name)
                        os.makedirs(os.path.dirname(target), exist_ok=True)
                        with zf.open(name) as src, open(target, "wb") as dst:
                            dst.write(src.read())

            with tempfile.NamedTemporaryFile(mode="w", suffix=".json", delete=False, encoding="utf-8") as tmp:
                tmp.write(data_json)
                tmp_path = tmp.name

            # ignorenonexistent: older backups still carry fields that have since
            # been removed from the models; skip those instead of failing.
            management.call_command("loaddata", tmp_path, ignorenonexistent=True)
            log_action(request, "restore", "Backup", uploaded.name)
            messages.success(request, "Backup restored successfully.")
        except (zipfile.BadZipFile, KeyError) as exc:
            messages.error(request, f"That doesn't look like a valid SA Systems backup file: {exc}")
        except Exception as exc:  # noqa: BLE001 — surface any restore failure clearly, don't crash
            messages.error(request, f"Restore failed: {exc}")
        finally:
            if tmp_path and os.path.exists(tmp_path):
                os.unlink(tmp_path)

    return redirect("backups:list")
