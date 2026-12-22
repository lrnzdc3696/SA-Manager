"""
Coverage for the Core app: dashboard data, the Trash aggregator view,
and the AuditLog helper.

Run with: python manage.py test apps.core
"""
from datetime import date

from django.contrib.auth.models import User
from django.test import TestCase
from django.urls import reverse

from apps.patients.models import Patient
from .models import AuditLog, log_action


class DashboardTests(TestCase):
    def test_counts_and_chart_data(self):
        Patient.objects.create(code=7000, name="Adult", sex="M", birthday=date(1990, 1, 1))
        Patient.objects.create(code=7001, name="Unknown Age", sex="F")

        resp = self.client.get(reverse("core:dashboard"))

        self.assertEqual(resp.context["registered_today_count"], 2)
        charts = resp.context["chart_data"]
        self.assertEqual(charts["sex"]["values"], [1, 1, 0])
        self.assertEqual(sum(charts["ages"]["values"]), 2)
        self.assertEqual(charts["ages"]["values"][-1], 1)
        self.assertEqual(charts["monthly"]["patients"][-1], 2)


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

    def test_staff_mode_blocked_from_backups(self):
        resp = self.client.get(reverse("backups:list"))
        self.assertEqual(resp.status_code, 302)
        resp = self.client.post(reverse("backups:create"))
        self.assertIn(reverse("accounts:login"), resp.url)

    def test_admin_mode_sees_deleted_records(self):
        patient = Patient.objects.create(code=7003, name="In Trash", sex="F")
        patient.soft_delete()
        User.objects.create_superuser("admin", "admin@example.com", "password123")
        self.client.login(username="admin", password="password123")
        resp = self.client.get(reverse("core:trash"))
        self.assertContains(resp, "In Trash")
