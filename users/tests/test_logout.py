from rest_framework.test import APITestCase
from rest_framework_simplejwt.exceptions import TokenError
from rest_framework_simplejwt.tokens import RefreshToken

from .factories import make_user


class LogoutTests(APITestCase):
    def setUp(self):
        self.user = make_user(username="mon-chat", email="black@cat.com")

    def test_logout_requires_refresh_token(self):
        response = self.client.post("/api/logout/", {}, format="json")
        self.assertEqual(response.status_code, 400)

    def test_logout_blacklists_refresh_token(self):
        refresh = RefreshToken.for_user(self.user)
        response = self.client.post(
            "/api/logout/", {"refresh": str(refresh)}, format="json"
        )
        self.assertEqual(response.status_code, 200)

        with self.assertRaises(TokenError):
            RefreshToken(str(refresh))
