import shutil
import tempfile

from django.contrib.auth.models import User
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.urls import reverse

from .models import Message

MEDIA = tempfile.mkdtemp()


@override_settings(MEDIA_ROOT=MEDIA)
class ChatTests(TestCase):
    @classmethod
    def tearDownClass(cls):
        super().tearDownClass()
        shutil.rmtree(MEDIA, ignore_errors=True)

    def setUp(self):
        self.ann = User.objects.create_user("ann", password="pw-123456")
        self.bob = User.objects.create_user("bob", password="pw-123456")
        self.cat = User.objects.create_user("cat", password="pw-123456")

    def send(self, user, **data):
        self.client.force_login(user)
        return self.client.post(reverse("chat:send"), data)

    def read(self, user, key):
        self.client.force_login(user)
        return self.client.get(reverse("chat:messages"), {"c": key}).json()["messages"]

    def test_signing_in_is_required(self):
        self.assertEqual(self.client.get(reverse("chat:home")).status_code, 302)
        self.assertEqual(self.client.get(reverse("chat:messages")).status_code, 401)

    def test_direct_messages_and_files_are_private(self):
        upload = SimpleUploadedFile("note.html", b"<script>alert(1)</script>")
        self.send(self.ann, c=f"u{self.bob.pk}", body="hi", file=upload)
        self.assertEqual(self.read(self.cat, f"u{self.ann.pk}"), [])
        url = reverse("chat:file", args=[Message.objects.get().pk])
        self.client.force_login(self.cat)
        self.assertEqual(self.client.get(url).status_code, 404)
        self.client.force_login(self.bob)
        self.assertEqual(self.client.get(reverse("chat:unread")).json()["total"], 1)
        response = self.client.get(url)
        self.assertIn("attachment", response["Content-Disposition"])
        self.assertEqual(response["Content-Type"], "application/octet-stream")
        response.close()
        self.assertEqual(len(self.read(self.bob, f"u{self.ann.pk}")), 1)
        self.assertEqual(self.client.get(reverse("chat:unread")).json()["total"], 0)

    def test_there_is_no_patient_lookup_channel(self):
        self.client.force_login(self.ann)
        self.assertEqual(self.client.get(reverse("chat:messages"), {"c": "lookup"}).status_code, 404)
        self.send(self.ann, c="team", body="/find 123")
        self.assertEqual(Message.objects.count(), 1)

    def test_notifications_show_the_newest_message(self):
        self.send(self.ann, c="team", body="lunch is here")
        self.send(self.ann, c=f"u{self.bob.pk}", body="call me")
        self.client.force_login(self.bob)
        items = self.client.get(reverse("chat:unread")).json()["items"]
        self.assertEqual([(i["title"], i["preview"]) for i in items],
                         [("ann", "call me"), ("SA Alvarez Staff", "ann: lunch is here")])
        self.client.force_login(self.cat)
        self.assertEqual(len(self.client.get(reverse("chat:unread")).json()["items"]), 1)
