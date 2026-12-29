from django.contrib.auth.models import User
from django.test import TestCase
from django.urls import reverse

from apps.patients.models import Patient, RecordPull
from .models import ApiKey


class ApiTests(TestCase):
    def setUp(self):
        Patient.objects.create(code=123, name="Cruz, Juan", sex="M", contact_number="0917")
        self.key = ApiKey(name="SA Messenger")
        self.raw = self.key.set_new_key()
        self.key.save()

    def get(self, key=None, **params):
        return self.client.get("/api/v1/patients/", params,
                               HTTP_AUTHORIZATION=f"Bearer {key or self.raw}")

    def test_needs_a_valid_active_key(self):
        self.assertEqual(self.client.get("/api/v1/patients/?code=123").status_code, 401)
        self.assertEqual(self.get("sam_wrong", code=123).status_code, 401)
        self.key.is_active = False
        self.key.save()
        self.assertEqual(self.get(code=123).status_code, 401)

    def test_lookup_returns_reply_and_logs_a_pull(self):
        data = self.get(code=123).json()
        self.assertIn("Cruz, Juan", data["reply"])
        self.assertNotIn("contact_number", data["results"][0])
        self.assertEqual(RecordPull.objects.get().source, "api")

    def test_permissions(self):
        self.key.can_details = True
        self.key.save()
        self.assertEqual(self.get(code=123).json()["results"][0]["contact_number"], "0917")
        self.key.can_lookup = False
        self.key.save()
        self.assertEqual(self.get(code=123).status_code, 403)

    def test_only_admins_manage_keys(self):
        self.assertEqual(self.client.get(reverse("api_keys:list")).status_code, 302)
        self.client.force_login(User.objects.create_superuser("a", "a@b.c", "pw-123456"))
        self.assertEqual(self.client.get(reverse("api_keys:list")).status_code, 200)
