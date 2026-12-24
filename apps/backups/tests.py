"""
Run with: python manage.py test apps.backups.tests
"""
import os
import tempfile
from apps.settings_app.models import SystemSettings
import io
import json
import zipfile

from django.contrib.auth.models import User
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase
from django.urls import reverse

from apps.patients.models import Patient


class OldBackupRestoreTests(TestCase):
    def test_backup_with_removed_fields_still_restores(self):
        data = [{"model": "patients.patient", "pk": 50, "fields": {
            "code": 8000, "name": "From Old Backup", "date_registered": "2026-01-01",
            "created_at": "2026-01-01T00:00:00Z", "updated_at": "2026-01-01T00:00:00Z",
            "file_status": "out", "status_changed_at": "2026-01-02T00:00:00Z",
        }}]
        buffer = io.BytesIO()
        with zipfile.ZipFile(buffer, "w") as zf:
            zf.writestr("data.json", json.dumps(data))
        User.objects.create_superuser("admin", "admin@example.com", "password123")
        self.client.login(username="admin", password="password123")

        self.client.post(reverse("backups:restore"), {
            "backup_file": SimpleUploadedFile("old.zip", buffer.getvalue()),
        })

        self.assertTrue(Patient.objects.filter(code=8000).exists())


class OpenRestoreLimitTests(TestCase):
    def restore(self, objects, extra=None):
        buffer = io.BytesIO()
        with zipfile.ZipFile(buffer, "w") as zf:
            zf.writestr("data.json", json.dumps(objects))
            for name, body in (extra or {}).items():
                zf.writestr(name, body)
        return self.client.post(reverse("backups:restore"), {
            "backup_file": SimpleUploadedFile("b.zip", buffer.getvalue()),
        }, follow=True)

    def test_without_login_cannot_create_accounts(self):
        self.restore([{"model": "auth.user", "pk": 99, "fields": {
            "username": "intruder", "password": "x", "is_superuser": True}}])
        self.assertFalse(User.objects.filter(username="intruder").exists())

    def test_without_login_keeps_ai_settings_and_restores_the_rest(self):
        settings_obj = SystemSettings.load()
        settings_obj.groq_model = "kept-model"
        settings_obj.save()
        self.restore([{"model": "settings_app.systemsettings", "pk": 1, "fields": {
            "groq_model": "other", "clinic_name": "Restored Clinic",
            "created_at": "2026-01-01T00:00:00Z", "updated_at": "2026-01-01T00:00:00Z"}}])
        settings_obj.refresh_from_db()
        self.assertEqual(settings_obj.groq_model, "kept-model")
        self.assertEqual(settings_obj.clinic_name, "Restored Clinic")

    def test_zip_entries_cannot_escape_the_reports_folder(self):
        with tempfile.TemporaryDirectory() as media, self.settings(MEDIA_ROOT=media):
            self.restore([], {"reports/../../escaped.txt": "x", "reports/ok.txt": "y"})
            self.assertTrue(os.path.exists(os.path.join(media, "reports", "ok.txt")))
            self.assertFalse(os.path.exists(os.path.join(os.path.dirname(media), "escaped.txt")))
