"""
Coverage for the Core app: dashboard counts, the Trash aggregator view,
and the AuditLog helper.

Run with: python manage.py test apps.core
"""
from datetime import timedelta

from django.contrib.auth.models import User
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from apps.patients.models import Patient
from .models import AuditLog, log_action


class DashboardCountTests(TestCase):
    def test_filed_out_today_vs_for_filing_split(self):
        now = timezone.now()
        today_patient = Patient.objects.create(code=7000, name="Filed Today", sex="M")
        today_patient.file_status = "out"
        today_patient.status_changed_at = now
        today_patient.save()

        older_patient = Patient.objects.create(code=7001, name="Filed Earlier", sex="F")
        older_patient.file_status = "out"
        older_patient.status_changed_at = now - timedelta(days=3)
        older_patient.save()

        resp = self.client.get(reverse("core:dashboard"))
        self.assertEqual(resp.context["filed_out_today_count"], 1)
        self.assertEqual(resp.context["for_filing_count"], 1)


class AuditLogTests(TestCase):
    def test_log_action_records_entry(self):
        factory_request = type("Req", (), {"user": type("U", (), {"is_authenticated": False})()})()
        log_action(factory_request, "delete", "Patient", "1234 - Test")
        entry = AuditLog.objects.first()
        self.assertEqual(entry.action, "delete")
        self.assertEqual(entry.module, "Patient")
        self.assertEqual(entry.user, "staff")

    def test_delete_action_is_logged_end_to_end(self):
        patient = Patient.objects.create(code=7002, name="Logged Delete", sex="M")
        self.client.post(reverse("patients:delete", args=[patient.pk]))
        self.assertTrue(AuditLog.objects.filter(module="Patient", action="delete").exists())


class TrashViewPermissionTests(TestCase):
    def test_staff_mode_blocked_from_trash(self):
        resp = self.client.get(reverse("core:trash"))
        self.assertEqual(resp.status_code, 302)

    def test_admin_mode_sees_deleted_records(self):
        patient = Patient.objects.create(code=7003, name="In Trash", sex="F")
        patient.soft_delete()
        User.objects.create_superuser("admin", "admin@example.com", "password123")
        self.client.login(username="admin", password="password123")
        resp = self.client.get(reverse("core:trash"))
        self.assertContains(resp, "In Trash")
