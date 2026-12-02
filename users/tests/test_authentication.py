from django.contrib.auth import get_user_model
from rest_framework.test import APITestCase

from .factories import jwt_for, make_user

User = get_user_model()


class AuthenticationTests(APITestCase):
    def setUp(self):
        self.password = "p=np-p=np"
        self.user = make_user(
            username="user", email="user@example.com", password=self.password
        )

    def test_login_returns_access_and_refresh_tokens(self):
        response = self.client.post(
            "/api/login/",
            {"username": self.user.username, "password": self.password},
            format="json",
        )
        self.assertEqual(response.status_code, 200)
        self.assertIn("access", response.data)
        self.assertIn("refresh", response.data)

    def test_login_rejects_wrong_password(self):
        response = self.client.post(
            "/api/login/",
            {"username": self.user.username, "password": "wrong-password"},
            format="json",
        )
        self.assertEqual(response.status_code, 401)

    def test_login_rejects_unknown_user(self):
        response = self.client.post(
            "/api/login/",
            {"username": "missing", "password": self.password},
            format="json",
        )
        self.assertEqual(response.status_code, 401)

    def test_refresh_rotates_refresh_token(self):
        _, refresh = jwt_for(self.user)
        response = self.client.post(
            "/api/refresh/", {"refresh": refresh}, format="json"
        )

        self.assertEqual(response.status_code, 200)
        self.assertIn("access", response.data)
        self.assertIn("refresh", response.data)
        self.assertNotEqual(response.data["refresh"], refresh)

    def test_rotated_refresh_token_cannot_be_reused(self):
        _, refresh = jwt_for(self.user)
        first = self.client.post("/api/refresh/", {"refresh": refresh}, format="json")
        self.assertEqual(first.status_code, 200)

        second = self.client.post("/api/refresh/", {"refresh": refresh}, format="json")
        self.assertIn(second.status_code, (400, 401))

    def test_refresh_rejects_missing_token(self):
        response = self.client.post("/api/refresh/", {}, format="json")
        self.assertIn(response.status_code, (400, 401))
