"""
Core coverage for the Patients app: model behavior (age calc, soft delete,
code uniqueness), search/sort/filter on the list view, and the Staff/Admin permission boundary on permanent delete.

Run with: python manage.py test apps.patients
"""
from datetime import date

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

    def test_trashed_record_releases_its_code(self):
        make_patient(19178, "Deleted Holder").soft_delete()
        patient = make_patient(119178, "Typo Code")
        resp = self.client.post(
            reverse("patients:update", args=[patient.pk]), {"name": patient.name, "code": 19178}
        )
        self.assertEqual(resp.status_code, 302)
        patient.refresh_from_db()
        self.assertEqual(patient.code, 19178)

    def test_active_codes_stay_unique(self):
        make_patient(1005, "Original")
        with self.assertRaises(Exception):
            make_patient(1005, "Duplicate Code")

    def test_restore_refused_when_code_was_reused(self):
        old = make_patient(1007, "Old Holder")
        old.soft_delete()
        make_patient(1007, "New Holder")
        User.objects.create_superuser("admin", "a@b.co", "password123")
        self.client.login(username="admin", password="password123")
        resp = self.client.post(reverse("patients:restore", args=[old.pk]))
        self.assertEqual(resp.status_code, 302)
        self.assertTrue(Patient.all_objects.get(pk=old.pk).is_deleted)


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
        self.assertContains(resp, "<mark>Alpha</mark> Test")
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
