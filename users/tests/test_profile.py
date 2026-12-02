from django.contrib.auth import get_user_model
from rest_framework.test import APITestCase

from .factories import make_user

User = get_user_model()


class ProfileTests(APITestCase):
    def setUp(self):
        self.user = make_user(username="wenksuk", email="wenksuk@outlook.com")
        self.other = make_user(username="wenksukk", email="prod.wenks@outlook.com")
        self.client.force_authenticate(user=self.user)

    def test_get_own_profile(self):
        response = self.client.get("/api/me/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["username"], self.user.username)

    def test_anonymous_user_cannot_access_private_profile(self):
        self.client.force_authenticate(user=None)
        response = self.client.get("/api/me/")
        self.assertIn(response.status_code, (401, 403))

    def test_user_can_update_own_bio(self):
        response = self.client.patch(
            "/api/me/", {"bio": "My updated bio"}, format="json"
        )
        self.assertEqual(response.status_code, 200)
        self.user.refresh_from_db()
        self.assertEqual(self.user.bio, "My updated bio")

    def test_user_cannot_change_another_users_profile_by_submitting_id(self):
        response = self.client.patch(
            "/api/me/",
            {
                "user_id": self.other.pk,
                "username": self.other.username,
                "bio": "This belongs to the authenticated user",
            },
            format="json",
        )
        self.assertEqual(response.status_code, 200)
        self.user.refresh_from_db()
        self.other.refresh_from_db()
        self.assertEqual(self.user.bio, "This belongs to the authenticated user")
        self.assertEqual(self.other.bio, "")

    def test_public_profile_is_accessible_without_authentication(self):
        self.client.force_authenticate(user=None)
        response = self.client.get(f"/api/{self.other.username}/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["username"], self.other.username)

    def test_inactive_user_has_no_public_profile(self):
        self.other.is_active = False
        self.other.save(update_fields=["is_active"])
        self.client.force_authenticate(user=None)
        response = self.client.get(f"/api/{self.other.username}/")
        self.assertEqual(response.status_code, 404)
