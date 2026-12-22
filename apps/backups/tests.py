"""
Run with: python manage.py test apps.backups.tests
"""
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
