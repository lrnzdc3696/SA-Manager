"""
Coverage for the X-ray app: optional patient linking, batch grouping, and
the pipe-delimited-style parsing helpers used by the batch tool.

Run with: python manage.py test apps.xray
"""
from datetime import date
from unittest import mock

from django.test import TestCase
from django.urls import reverse

from apps.patients.models import Patient
from apps.settings_app.crypto import encrypt_value
from apps.settings_app.models import SystemSettings
from .models import XRayResult, XRayBatch
from .views import SORTS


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


class XRayWorkflowTests(TestCase):
    def save(self, *rows):
        return self.client.post(reverse("xray:save"), {"patients": list(rows)}, content_type="application/json")

    def test_save_reports_linked_and_unlinked(self):
        patient = Patient.objects.create(code=6100, name="DOE, JANE", sex="F")
        resp = self.save(
            {"name": "DOE, JANE", "patient_id": patient.pk, "age": "30", "sex": "F", "date_of_exam": "03/09/2026"},
            {"name": "NOBODY, NED", "age": "5 mos", "report": "Clear."},
        )
        data = resp.json()
        self.assertTrue(data["success"])
        first, second = XRayResult.objects.order_by("pk")
        self.assertEqual((first.patient, first.date_of_exam), (patient, date(2026, 3, 9)))
        self.assertIsNone(second.patient)
        self.assertEqual({first.status, second.status}, {"created"})
        self.assertEqual(first.batch_id, second.batch_id)

    def test_generate_marks_printed_without_downgrading_submitted(self):
        a, b = make_xray(), make_xray(status="submitted")
        resp = self.client.post(reverse("xray:bulk"), {"action": "generate", "ids": [a.pk, b.pk]})
        self.assertEqual(resp["Content-Type"], "application/pdf")
        a.refresh_from_db()
        b.refresh_from_db()
        self.assertEqual((a.status, b.status), ("printed", "submitted"))

    def test_bulk_status_and_delete_of_unlinked_results(self):
        a, b = make_xray(), make_xray()
        self.client.post(reverse("xray:bulk"), {"action": "status", "status": "submitted", "ids": [a.pk, b.pk]})
        self.assertEqual(XRayResult.objects.filter(status="submitted").count(), 2)
        self.client.post(reverse("xray:bulk"), {"action": "delete", "ids": [a.pk]})
        self.assertEqual(list(XRayResult.objects.all()), [b])

    def test_history_views_search_and_sort(self):
        batch = XRayBatch.objects.create()
        make_xray(sname="ALPHA, A", batch=batch, date_of_exam=date(2026, 3, 9))
        make_xray(sname="BETA, B")  # not in a group
        for view in ("group", "individual", "date"):
            for key, *_ in SORTS[view]:
                resp = self.client.get(reverse("xray:list"), {"view": view, "sort": key})
                self.assertContains(resp, "ALPHA, A")
                self.assertContains(resp, "BETA, B")
            resp = self.client.get(reverse("xray:list"), {"view": view, "q": "03/09/2026"})
            self.assertContains(resp, "ALPHA, A")
            self.assertNotContains(resp, "BETA, B")

    def test_parse_sends_configured_model_and_prompt(self):
        settings_obj = SystemSettings.load()
        settings_obj.grok_api_key_encrypted = encrypt_value("test-key")
        settings_obj.save()
        reply = mock.Mock(ok=True)
        reply.json.return_value = {"choices": [{"message": {"content": '```json\n[{"name": "X"}]\n```'}}]}
        with mock.patch("apps.xray.groq_client.requests.post", return_value=reply) as post:
            resp = self.client.post(reverse("xray:parse"), {"text": "raw"}, content_type="application/json")
        self.assertEqual(resp.json()["data"], [{"name": "X"}])
        payload = post.call_args.kwargs["json"]
        self.assertEqual(payload["model"], "openai/gpt-oss-120b")
        self.assertIn(r'separated by \n', payload["messages"][0]["content"])


class GroupEditAndPrintTests(TestCase):
    def setUp(self):
        self.batch = XRayBatch.objects.create()
        self.rows = [make_xray(batch=self.batch, sname=n, case_number=c)
                     for n, c in (("CRUZ, ANA", "100"), ("REYES, BEN", "99"))]

    def test_group_title_is_date_then_last_names(self):
        resp = self.client.get(reverse("xray:list"))
        self.assertContains(resp, f"{date.today():%b %d, %Y}: CRUZ, REYES")

    def test_case_numbers_sort_numerically(self):
        resp = self.client.get(reverse("xray:list"), {"view": "individual", "sort": "case_asc"})
        self.assertEqual([r.case_number for r in resp.context["page_obj"]], ["99", "100"])

    def test_edit_group_saves_every_row(self):
        url = reverse("xray:group_edit") + "?ids=" + ",".join(str(r.pk) for r in self.rows)
        formset = self.client.get(url).context["formset"]
        data = {"form-TOTAL_FORMS": 2, "form-INITIAL_FORMS": 2}
        for form in formset:
            for name in form.fields:
                value = form[name].value()
                data[f"{form.prefix}-{name}"] = "" if value is None else value
        data["form-0-examination"] = "Changed A"
        data["form-1-examination"] = "Changed B"
        data["next"] = "https://elsewhere.example/"
        resp = self.client.post(url, data)
        self.assertRedirects(resp, reverse("xray:list"), fetch_redirect_response=False)
        self.assertEqual(sorted(XRayResult.objects.values_list("examination", flat=True)),
                         ["Changed A", "Changed B"])

    def test_unknown_sex_and_age_stay_blank(self):
        self.client.post(reverse("xray:save"), {"patients": [{"name": "NO, DETAILS"}]},
                         content_type="application/json")
        saved = XRayResult.objects.get(sname="NO, DETAILS")
        self.assertEqual((saved.sex, saved.age), ("", 0))


class ResultFileNameTests(TestCase):
    def test_generated_pdf_is_named_by_date_and_surname(self):
        result = XRayResult.objects.create(sname="CRUZ, JUAN", age=30, sex="M",
                                           date_of_exam=date(2026, 3, 9), examination="CHEST PA", report="ok")
        response = self.client.post(reverse("xray:bulk"), {"action": "generate", "ids": [result.pk]})
        self.assertIn("2026-03-09", response["Content-Disposition"])
        self.assertIn("CRUZ", response["Content-Disposition"].upper())
