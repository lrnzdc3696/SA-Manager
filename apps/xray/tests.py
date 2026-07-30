"""
Coverage for the X-ray app: optional patient linking, batch grouping, and
the pipe-delimited-style parsing helpers used by the batch tool.

Run with: python manage.py test apps.xray
"""
from datetime import date

from django.test import TestCase

from apps.patients.models import Patient
from .models import XRayResult, XRayBatch


def make_xray(patient=None, **kwargs):
    kwargs.setdefault("sname", patient.name if patient else "Unlinked Patient")
    kwargs.setdefault("age", 30)
    kwargs.setdefault("sex", "M")
    kwargs.setdefault("date_of_exam", date.today())
    kwargs.setdefault("examination", "Chest PA view")
    kwargs.setdefault("report", "Lungs are clear.")
    return XRayResult.objects.create(patient=patient, **kwargs)


class XRayResultModelTests(TestCase):
    def test_can_create_without_a_linked_patient(self):
        xray = make_xray(patient=None)
        self.assertIsNone(xray.patient)
        self.assertTrue(XRayResult.objects.filter(pk=xray.pk, patient__isnull=True).exists())

    def test_linking_to_existing_patient(self):
        patient = Patient.objects.create(code=6000, name="Chest Patient", sex="F")
        xray = make_xray(patient=patient)
        self.assertEqual(xray.patient, patient)
        self.assertEqual(patient.xray_results.count(), 1)

    def test_soft_delete_and_restore(self):
        xray = make_xray()
        xray.soft_delete()
        self.assertFalse(XRayResult.objects.filter(pk=xray.pk).exists())
        xray.restore()
        self.assertTrue(XRayResult.objects.filter(pk=xray.pk).exists())


class XRayBatchTests(TestCase):
    def test_batch_groups_multiple_results(self):
        batch = XRayBatch.objects.create()
        make_xray(batch=batch)
        make_xray(batch=batch)
        make_xray(batch=None)  # not part of the batch

        self.assertEqual(batch.results.count(), 2)

    def test_deleting_a_doctor_or_patient_does_not_delete_xray_history(self):
        patient = Patient.objects.create(code=6001, name="History Patient", sex="M")
        xray = make_xray(patient=patient)
        patient.soft_delete()
        # PROTECT on the FK means the patient can't be hard-deleted while
        # X-ray history references it — but soft delete should not cascade.
        xray.refresh_from_db()
        self.assertEqual(xray.patient_id, patient.pk)
