from rest_framework.test import APITestCase

from .factories import jwt_for, make_user


class PasswordChangeTests(APITestCase):
    def setUp(self):
        self.old_password = "qweqwe45678"
        self.new_password = "5234672345670dfggdfsgdfsg"
        self.user = make_user(
            username="qweqwe",
            email="password@example.com",
            password=self.old_password,
        )
        access, self.refresh = jwt_for(self.user)
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {access}")

    def test_changes_password_with_correct_current_password(self):
        response = self.client.post(
            "/api/change-password/",
            {
                "current_password": self.old_password,
                "new_password": self.new_password,
            },
            format="json",
        )
        self.assertEqual(response.status_code, 200)
        self.user.refresh_from_db()
        self.assertTrue(self.user.check_password(self.new_password))
        self.assertFalse(self.user.check_password(self.old_password))

    def test_rejects_incorrect_current_password(self):
        response = self.client.post(
            "/api/change-password/",
            {
                "current_password": "wrong-password",
                "new_password": self.new_password,
            },
            format="json",
        )
        self.assertEqual(response.status_code, 400)

    def test_rejects_same_password(self):
        response = self.client.post(
            "/api/change-password/",
            {
                "current_password": self.old_password,
                "new_password": self.old_password,
            },
            format="json",
        )
        self.assertEqual(response.status_code, 400)

    def test_rejects_weak_new_password(self):
        response = self.client.post(
            "/api/change-password/",
            {"current_password": self.old_password, "new_password": "123"},
            format="json",
        )
        self.assertEqual(response.status_code, 400)

    def test_password_change_invalidates_old_refresh_token(self):
        response = self.client.post(
            "/api/change-password/",
            {
                "current_password": self.old_password,
                "new_password": self.new_password,
            },
            format="json",
        )
        self.assertEqual(response.status_code, 200)

        refresh_response = self.client.post(
            "/api/refresh/", {"refresh": self.refresh}, format="json"
        )
        self.assertIn(refresh_response.status_code, (400, 401))

    def test_password_change_requires_authentication(self):
        self.client.credentials()
        response = self.client.post(
            "/api/change-password/",
            {
                "current_password": self.old_password,
                "new_password": self.new_password,
            },
            format="json",
        )
        self.assertIn(response.status_code, (401, 403))
