import base64
import shutil
import tempfile
from pathlib import Path

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import override_settings
from rest_framework.test import APITestCase

from .factories import make_user

# A valid, tiny 1x1 PNG.
PNG_BYTES = base64.b64decode(
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAIAAACQd1PeAAAADElEQVR4nGP4z8AAAAMBAQDJ/pLvAAAAAElFTkSuQmCC"
)


class AvatarTests(APITestCase):
    def setUp(self):
        self.user = make_user(username="user", email="no-reply@example.com")
        self.client.force_authenticate(user=self.user)
        self.media_dir = tempfile.mkdtemp(prefix="gitspace-test-media-")
        self.settings_override = override_settings(MEDIA_ROOT=Path(self.media_dir))
        self.settings_override.enable()
        self.addCleanup(self.settings_override.disable)
        self.addCleanup(shutil.rmtree, self.media_dir, True)

    def test_uploads_image_to_avatar_field(self):
        image = SimpleUploadedFile("avatar.png", PNG_BYTES, content_type="image/png")
        response = self.client.patch("/api/me/", {"avatar": image}, format="multipart")

        self.assertEqual(response.status_code, 200)
        self.user.refresh_from_db()
        self.assertTrue(self.user.avatar)
        self.assertTrue(self.user.avatar.name.startswith("avatars/"))
        self.assertTrue(Path(self.user.avatar.path).exists())

    def test_rejects_non_image_file(self):
        uploaded = SimpleUploadedFile(
            "not-image.txt", b"this is not an image", content_type="text/plain"
        )
        response = self.client.patch(
            "/api/me/", {"avatar": uploaded}, format="multipart"
        )
        self.assertEqual(response.status_code, 400)

    def test_avatar_can_be_cleared_with_null(self):
        image = SimpleUploadedFile("avatar.png", PNG_BYTES, content_type="image/png")
        self.client.patch("/api/me/", {"avatar": image}, format="multipart")
        response = self.client.patch("/api/me/", {"avatar": None}, format="json")

        self.assertEqual(response.status_code, 200)
        self.user.refresh_from_db()
        self.assertFalse(self.user.avatar)
