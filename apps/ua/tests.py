"""
Coverage for the UA app: requesting-physician auto-assignment (age-range
table + the Settings override), optional patient linking, and soft delete.

Run with: python manage.py test apps.ua
"""
from datetime import date

from django.test import TestCase

from apps.patients.models import Patient
from apps.accounts.models import Doctor
from apps.settings_app.models import SystemSettings
from .models import UAResult


class DoctorAgeMatchingTests(TestCase):
    def setUp(self):
        self.pedia = Doctor.objects.create(name="Dr. Pedia", min_age=0, max_age=17)
        self.adult = Doctor.objects.create(name="Dr. Adult", min_age=18, max_age=None)

    def test_matches_pedia_for_child(self):
        self.assertEqual(Doctor.for_age(10), self.pedia)

    def test_matches_adult_for_adult(self):
        self.assertEqual(Doctor.for_age(45), self.adult)

    def test_no_match_returns_none(self):
        Doctor.objects.all().delete()
        self.assertIsNone(Doctor.for_age(10))

    def test_inactive_doctor_is_skipped(self):
        self.pedia.is_active = False
        self.pedia.save()
        self.assertIsNone(Doctor.for_age(10))


class SettingsOverrideTests(TestCase):
    """The explicit 'current doctor' settings should win over the age-range table."""

    def setUp(self):
        self.table_pedia = Doctor.objects.create(name="Table Pedia", min_age=0, max_age=17)
        self.override_pedia = Doctor.objects.create(name="Override Pedia", min_age=0, max_age=99)

    def test_settings_override_wins_for_pedia(self):
        settings_obj = SystemSettings.load()
        settings_obj.current_pedia_doctor = self.override_pedia
        settings_obj.save()
        self.assertEqual(settings_obj.doctor_for_age(10), self.override_pedia)

    def test_falls_back_to_age_range_table_when_unset(self):
        settings_obj = SystemSettings.load()
        self.assertEqual(settings_obj.doctor_for_age(10), self.table_pedia)


class UAResultModelTests(TestCase):
    def test_can_create_without_a_linked_patient(self):
        """Optional linking: a UA result should save fine with no patient yet."""
        ua = UAResult.objects.create(
            patient=None, name="Walk-in Patient", age=25, sex="F",
            date_received=date.today(), ph="6.0", sugar="Negative", protein="Negative",
            specific_gravity="1.010", pus_cells="0-3/HPF", red_blood_cells="0-3/HPF",
            mucous_thread="Rare", epithelial_cells="Few", bacteria="None",
        )
        self.assertIsNone(ua.patient)
        self.assertTrue(UAResult.objects.filter(pk=ua.pk, patient__isnull=True).exists())

    def test_soft_delete_and_restore(self):
        patient = Patient.objects.create(code=5000, name="UA Patient", sex="M")
        ua = UAResult.objects.create(
            patient=patient, name=patient.name, age=30, sex="M",
            date_received=date.today(), ph="6.0", sugar="Negative", protein="Negative",
            specific_gravity="1.010", pus_cells="0-3/HPF", red_blood_cells="0-3/HPF",
            mucous_thread="Rare", epithelial_cells="Few", bacteria="None",
        )
        ua.soft_delete()
        self.assertFalse(UAResult.objects.filter(pk=ua.pk).exists())
        ua.restore()
        self.assertTrue(UAResult.objects.filter(pk=ua.pk).exists())
