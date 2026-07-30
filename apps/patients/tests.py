"""
Core coverage for the Patients app: model behavior (age calc, soft delete,
code uniqueness), search/sort/filter on the list view, file-out workflow,
and the Staff/Admin permission boundary on permanent delete.

Run with: python manage.py test apps.patients
"""
from datetime import date, timedelta

from django.contrib.auth.models import User
from django.test import TestCase
from django.urls import reverse

from .models import Patient


def make_patient(code, name, **kwargs):
    kwargs.setdefault("sex", "M")
    return Patient.objects.create(code=code, name=name, **kwargs)


class PatientModelTests(TestCase):
    def test_age_computed_from_birthday(self):
        birthday = date.today().replace(year=date.today().year - 30)
        patient = make_patient(1001, "Juan Dela Cruz", birthday=birthday)
        self.assertEqual(patient.age, 30)

    def test_age_is_none_without_birthday(self):
        patient = make_patient(1002, "No Birthday Patient")
        self.assertIsNone(patient.age)

    def test_soft_delete_hides_from_default_manager(self):
        patient = make_patient(1003, "To Be Deleted")
        patient.soft_delete()
        self.assertFalse(Patient.objects.filter(pk=patient.pk).exists())
        self.assertTrue(Patient.all_objects.filter(pk=patient.pk).exists())
        self.assertTrue(patient.is_deleted)
        self.assertIsNotNone(patient.deleted_at)

    def test_restore_brings_it_back(self):
        patient = make_patient(1004, "Restore Me")
        patient.soft_delete()
        patient.restore()
        self.assertTrue(Patient.objects.filter(pk=patient.pk).exists())
        self.assertFalse(patient.is_deleted)
        self.assertIsNone(patient.deleted_at)

    def test_code_must_be_unique_even_against_trashed_records(self):
        patient = make_patient(1005, "Original")
        patient.soft_delete()
        with self.assertRaises(Exception):
            # DB-level unique constraint should still fire for a trashed code.
            Patient.objects.create(code=1005, name="Duplicate Code", sex="F")

    def test_default_file_status_is_in(self):
        patient = make_patient(1006, "Fresh Patient")
        self.assertEqual(patient.file_status, "in")
        self.assertFalse(patient.is_file_out)
        self.assertFalse(patient.is_missing)


class PatientSearchViewTests(TestCase):
    def setUp(self):
        make_patient(2600, "Alpha Test")
        make_patient(2601, "Beta Sample")
        make_patient(9999, "Gamma Nine")

    def test_search_by_partial_code(self):
        resp = self.client.get(reverse("patients:list"), {"q": "260"})
        self.assertContains(resp, "Alpha Test")
        self.assertContains(resp, "Beta Sample")
        self.assertNotContains(resp, "Gamma Nine")

    def test_search_by_partial_name(self):
        resp = self.client.get(reverse("patients:list"), {"q": "alpha"})
        self.assertContains(resp, "Alpha Test")
        self.assertNotContains(resp, "Beta Sample")

    def test_code_range_search(self):
        resp = self.client.get(reverse("patients:list"), {"q": "2600-2601"})
        self.assertContains(resp, "Alpha Test")
        self.assertContains(resp, "Beta Sample")
        self.assertNotContains(resp, "Gamma Nine")

    def test_sort_by_code_desc(self):
        resp = self.client.get(reverse("patients:list"), {"sort": "code_desc"})
        content = resp.content.decode()
        self.assertLess(content.index("Gamma Nine"), content.index("Beta Sample"))


class FileOutWorkflowTests(TestCase):
    def test_copy_and_file_out_flips_status(self):
        patient = make_patient(3000, "File Out Candidate", birthday=date(1990, 5, 1))
        resp = self.client.post(reverse("patients:copy_and_file_out", args=[patient.pk]))
        self.assertEqual(resp.status_code, 200)
        patient.refresh_from_db()
        self.assertEqual(patient.file_status, "out")
        self.assertIsNotNone(patient.status_changed_at)
        # Clipboard payload should be raw values, no "Code:"/"Name:" labels.
        data = resp.json()
        self.assertNotIn("Code:", data["clipboard_text"])
        self.assertIn("3000", data["clipboard_text"])

    def test_file_out_return_marks_in(self):
        patient = make_patient(3001, "Returning Patient", file_status="out")
        resp = self.client.post(reverse("patients:file_out_return", args=[patient.pk]))
        self.assertEqual(resp.status_code, 302)
        patient.refresh_from_db()
        self.assertEqual(patient.file_status, "in")


class PermanentDeletePermissionTests(TestCase):
    """Permanent delete is Admin-only — Staff Mode (no login) must be blocked."""

    def setUp(self):
        self.patient = make_patient(4000, "Sensitive Record")
        self.patient.soft_delete()

    def test_staff_mode_cannot_permanently_delete(self):
        resp = self.client.post(reverse("patients:permanent_delete", args=[self.patient.pk]))
        self.assertNotEqual(resp.status_code, 200)
        self.assertTrue(Patient.all_objects.filter(pk=self.patient.pk).exists())

    def test_admin_mode_can_permanently_delete(self):
        admin = User.objects.create_superuser("admin", "admin@example.com", "password123")
        self.client.force_login(admin)
        resp = self.client.post(reverse("patients:permanent_delete", args=[self.patient.pk]))
        self.assertEqual(resp.status_code, 302)
        self.assertFalse(Patient.all_objects.filter(pk=self.patient.pk).exists())
