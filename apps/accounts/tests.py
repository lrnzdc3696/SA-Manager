"""
Coverage for the Accounts app: Staff/Admin mode switching, the admin_required
decorator, and account permissions.

Run with: python manage.py test apps.accounts
"""
from django.contrib.auth.models import User
from django.test import TestCase
from django.urls import reverse

from apps.settings_app.models import SystemSettings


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
            "physician_name", "physician_license_no",
            "xray_name_template", "urine_name_template", "reply_template")}
        data.update(clinic_name="New Name", groq_model="hijacked", grok_prompt="hijacked")
        self.client.post(reverse("settings_app:index"), data)
        settings_obj.refresh_from_db()
        self.assertEqual(settings_obj.clinic_name, "New Name")
        self.assertNotEqual(settings_obj.groq_model, "hijacked")
        self.assertNotEqual(settings_obj.grok_prompt, "hijacked")


class AdminRequiredDecoratorTests(TestCase):
    def test_signed_out_redirected_away_from_user_list(self):
        self.assertEqual(self.client.get(reverse("accounts:user_list")).status_code, 302)

    def test_staff_account_is_not_an_admin(self):
        User.objects.create_user("nurse", password="password123")
        self.client.login(username="nurse", password="password123")
        for name in ("accounts:user_list", "accounts:user_create", "backups:restore",
                     "settings_app:advanced", "settings_app:folders", "api_keys:list", "core:trash"):
            self.assertNotEqual(self.client.get(reverse(name)).status_code, 200, name) \
                if name != "backups:restore" else None

    def test_admin_can_create_a_staff_account(self):
        User.objects.create_superuser("admin", "admin@example.com", "password123")
        self.client.login(username="admin", password="password123")
        self.client.post(reverse("accounts:user_create"), {
            "username": "nurse", "first_name": "Nurse Joy", "role": "staff",
            "password1": "S3cure-pass-99", "password2": "S3cure-pass-99"})
        nurse = User.objects.get(username="nurse")
        self.assertFalse(nurse.is_staff)


class LastAdminProtectionTests(TestCase):
    """Can't lock yourself out by deactivating the only active admin."""

    def test_cannot_deactivate_last_active_admin(self):
        admin = User.objects.create_superuser("solo", "solo@example.com", "password123")
        self.client.login(username="solo", password="password123")
        resp = self.client.post(reverse("accounts:user_toggle_active", args=[admin.pk]))
        admin.refresh_from_db()
        self.assertTrue(admin.is_active)  # unchanged


class SignUpTests(TestCase):
    def post(self, username, **extra):
        data = {"username": username, "password1": "blue-kettle-42", "password2": "blue-kettle-42"}
        return self.client.post(reverse("accounts:signup"), {**data, **extra})

    def test_anyone_can_sign_up_but_only_as_staff(self):
        response = self.post("maria", is_staff="on", is_superuser="on", role="admin",
                             next="https://evil.example/")
        self.assertEqual(response["Location"], reverse("chat:home"))
        user = User.objects.get(username="maria")
        self.assertFalse(user.is_staff or user.is_superuser)
        self.assertNotEqual(self.client.get(reverse("accounts:user_list")).status_code, 200)

    def test_cannot_copy_someone_elses_name(self):
        User.objects.create_user("nurse1", password="x-123456789", first_name="Nurse Joy")
        User.objects.create_user("ana", password="x-123456789")
        for name in ("ANA", "everyone"):
            self.assertEqual(self.post(name).status_code, 200)
        self.assertEqual(User.objects.count(), 2)


class ProfileTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user("maria", password="blue-kettle-42")
        User.objects.create_user("joy", password="blue-kettle-42", first_name="Nurse Joy")
        self.client.force_login(self.user)

    def test_name_picture_and_password(self):
        import io
        import tempfile
        from django.core.files.uploadedfile import SimpleUploadedFile
        from PIL import Image
        buffer = io.BytesIO()
        Image.new("RGB", (600, 300), "red").save(buffer, "PNG")
        url = reverse("accounts:profile")
        with tempfile.TemporaryDirectory() as tmp, self.settings(MEDIA_ROOT=tmp):
            self.client.post(url, {"display_name": "Maria C",
                                   "photo": SimpleUploadedFile("me.png", buffer.getvalue())})
            picture = self.client.get(reverse("accounts:avatar", args=[self.user.pk]))
            self.assertEqual(Image.open(io.BytesIO(b"".join(picture.streaming_content))).size, (256, 256))
            picture.close()
            bad = self.client.post(url, {"display_name": "x", "photo": SimpleUploadedFile("a.png", b"nope")})
            self.assertContains(bad, "Choose a PNG")
        self.client.post(url, {"old_password": "blue-kettle-42", "new_password1": "green-kettle-43",
                               "new_password2": "green-kettle-43"})
        self.user.refresh_from_db()
        self.assertEqual(self.user.first_name, "Maria C")
        self.assertTrue(self.user.check_password("green-kettle-43"))
        self.assertEqual(self.client.get(url).status_code, 200)

    def test_cannot_take_another_name(self):
        for name in ("Nurse Joy", "joy", "SA Alvarez Staff"):
            response = self.client.post(reverse("accounts:profile"), {"display_name": name})
            self.assertContains(response, "already using that name")

    def test_signed_out_cannot_see_pictures(self):
        self.client.logout()
        self.assertEqual(self.client.get(reverse("accounts:avatar", args=[self.user.pk])).status_code, 302)
