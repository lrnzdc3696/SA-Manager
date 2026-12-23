"""
Coverage for the Accounts app: Staff/Admin mode switching, the admin_required
decorator, and Doctor CRUD permissions.

Run with: python manage.py test apps.accounts
"""
from django.contrib.auth.models import User
from django.test import TestCase
from django.urls import reverse

from apps.settings_app.models import SystemSettings
from .models import Doctor


class ModeSwitchingTests(TestCase):
    def test_default_is_staff_mode(self):
        resp = self.client.get(reverse("core:dashboard"))
        self.assertContains(resp, 'id="themeSelect"')  # sanity: page renders at all
        # No admin-only links should appear for an anonymous session.
        self.assertNotContains(resp, reverse("core:trash"))
        self.assertNotContains(resp, reverse("backups:list"))

    def test_login_switches_to_admin_mode(self):
        User.objects.create_superuser("admin", "admin@example.com", "password123")
        self.client.login(username="admin", password="password123")
        resp = self.client.get(reverse("settings_app:index"))
        self.assertContains(resp, reverse("core:trash"))
        self.assertContains(resp, reverse("backups:list"))


class SettingsAccessTests(TestCase):
    def test_staff_get_general_and_activity_but_not_ai_config(self):
        resp = self.client.get(reverse("settings_app:index"))
        self.assertContains(resp, "Clinic Letterhead")
        self.assertNotContains(resp, "groq_api_key")
        self.assertNotContains(resp, "grok_prompt")
        self.assertEqual(self.client.get(reverse("core:activity_log")).status_code, 200)
        self.assertEqual(self.client.get(reverse("settings_app:advanced")).status_code, 302)

    def test_staff_saving_general_settings_cannot_change_ai_config(self):
        settings_obj = SystemSettings.load()
        data = {f: getattr(settings_obj, f) for f in (
            "clinic_address", "clinic_tel", "medtech_name", "medtech_license_no",
            "physician_name", "physician_license_no")}
        data.update(clinic_name="New Name", groq_model="hijacked", grok_prompt="hijacked")
        self.client.post(reverse("settings_app:index"), data)
        settings_obj.refresh_from_db()
        self.assertEqual(settings_obj.clinic_name, "New Name")
        self.assertNotEqual(settings_obj.groq_model, "hijacked")
        self.assertNotEqual(settings_obj.grok_prompt, "hijacked")


class AdminRequiredDecoratorTests(TestCase):
    def setUp(self):
        self.doctor = Doctor.objects.create(name="Dr. Test", min_age=0, max_age=17)

    def test_staff_mode_redirected_away_from_doctor_list(self):
        resp = self.client.get(reverse("accounts:doctor_list"))
        self.assertEqual(resp.status_code, 302)

    def test_admin_mode_can_access_doctor_list(self):
        User.objects.create_superuser("admin", "admin@example.com", "password123")
        self.client.login(username="admin", password="password123")
        resp = self.client.get(reverse("accounts:doctor_list"))
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, "Dr. Test")


class LastAdminProtectionTests(TestCase):
    """Can't lock yourself out by deactivating the only active admin."""

    def test_cannot_deactivate_last_active_admin(self):
        admin = User.objects.create_superuser("solo", "solo@example.com", "password123")
        self.client.login(username="solo", password="password123")
        resp = self.client.post(reverse("accounts:user_toggle_active", args=[admin.pk]))
        admin.refresh_from_db()
        self.assertTrue(admin.is_active)  # unchanged
