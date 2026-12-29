import json
import os
import tempfile
from datetime import date

from django.contrib.auth.models import User
from django.test import TestCase
from django.urls import reverse

from apps.backups.models import BackupRecord
from apps.backups.views import _keep_newer_settings
from apps.core.folders import default_pdf_folder, resolve_pdf_folder
from apps.core.naming import build_name
from apps.patients.models import Patient, RecordPull
from apps.patients.skipped import skipped_ranges, skipped_total
from apps.settings_app.models import SystemSettings


class SkippedAndPullTests(TestCase):
    def test_skipped_codes(self):
        for code in (2, 3, 7):
            Patient.objects.create(code=code, name=f"P{code}", sex="M")
        self.assertEqual(list(skipped_ranges()), [(1, 1), (4, 6)])
        self.assertEqual(skipped_total(skipped_ranges()), 4)
        self.assertContains(self.client.get(reverse("patients:skipped")), "4")
        self.assertContains(self.client.get(reverse("core:dashboard")), "Skipped Codes: 4")

    def test_copy_logs_history(self):
        patient = Patient.objects.create(code=1, name="Cruz, Juan", sex="M")
        for _ in range(2):
            self.client.post(reverse("patients:copy_info", args=[patient.pk]))
        self.assertEqual(RecordPull.objects.filter(patient=patient).count(), 2)
        self.assertContains(self.client.get(reverse("patients:detail", args=[patient.pk])), "Pull-out History")


class NamingAndFolderTests(TestCase):
    def test_name(self):
        name = build_name("{date} {surnames}", [date(2026, 3, 9)], ["CRUZ, JUAN", "REYES, ANA"])
        self.assertTrue(name.startswith("2026-03-09"), name)
        self.assertNotIn("/", build_name("../{surnames}", [date(2026, 3, 9)], ["A/B, C"]))

    def test_windows_path_on_linux_uses_default(self):
        if os.name != "nt":
            self.assertEqual(resolve_pdf_folder(r"C:\Reports"), default_pdf_folder())
        self.assertEqual(resolve_pdf_folder(""), default_pdf_folder())

    def test_folder_browser_is_admin_only(self):
        url = reverse("settings_app:folders")
        self.assertEqual(self.client.get(url).status_code, 302)
        self.client.force_login(User.objects.create_superuser("a", "a@b.c", "pw-123456"))
        with tempfile.TemporaryDirectory() as tmp:
            self.client.post(url, {"parent": tmp, "name": "Reports"})
            data = self.client.get(url, {"path": tmp}).json()
            self.assertEqual([f["name"] for f in data["folders"]], ["Reports"])
            self.assertEqual(self.client.post(url, {"parent": tmp, "name": ".."}).status_code, 400)


class BackupReminderTests(TestCase):
    def test_reminder_until_downloaded(self):
        self.assertNotContains(self.client.get(reverse("core:dashboard")), 'class="backup-reminder"')
        Patient.objects.create(code=1, name="P", sex="M")
        self.assertContains(self.client.get(reverse("core:dashboard")), "backup-reminder")
        with tempfile.TemporaryDirectory() as tmp, self.settings(BACKUP_ROOT=tmp):
            response = self.client.post(reverse("backups:download_now"))
            self.assertEqual(response["Content-Type"], "application/zip")
        self.assertIsNotNone(BackupRecord.objects.get().downloaded_at)
        self.assertNotContains(self.client.get(reverse("core:dashboard")), 'class="backup-reminder"')

    def test_old_backup_keeps_newer_settings(self):
        current = SystemSettings.load()
        current.pedia_doctor_name = "Dr. Keep"
        current.save()
        old = json.dumps([{"model": "settings_app.systemsettings", "pk": 1, "fields": {"clinic_name": "Old"}}])
        fields = json.loads(_keep_newer_settings(old))[0]["fields"]
        self.assertEqual((fields["clinic_name"], fields["pedia_doctor_name"]), ("Old", "Dr. Keep"))
