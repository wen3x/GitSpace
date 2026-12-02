from unittest.mock import patch

from django.core import mail
from django.test import override_settings
from rest_framework.test import APITestCase

from users.tasks import send_email_change_confirmation
from users.tokens import generate_email_change_token

from .factories import jwt_for, make_user


class EmailChangeTests(APITestCase):
    def setUp(self):
        self.user = make_user(username="user", email="wen3x@gmail.com")
        self.other = make_user(username="usersecond", email="qwerty@gmail.com")
        access, _ = jwt_for(self.user)
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {access}")

    @patch("users.views.send_email_change_confirmation.delay")
    def test_change_email_request_schedules_confirmation(self, send_task):
        with self.captureOnCommitCallbacks(execute=True):
            response = self.client.post(
                "/api/change-email/",
                {"new_email": "wen3xxx@gmail.com"},
                format="json",
            )
        self.assertEqual(response.status_code, 202)
        send_task.assert_called_once_with(self.user.pk, "wen3xxx@gmail.com")

    def test_change_email_rejects_existing_address_case_insensitively(self):
        response = self.client.post(
            "/api/change-email/",
            {"new_email": "QWERTY@gmail.com"},
            format="json",
        )
        self.assertEqual(response.status_code, 400)

    def test_change_email_rejects_current_address(self):
        response = self.client.post(
            "/api/change-email/",
            {"new_email": self.user.email.upper()},
            format="json",
        )
        self.assertEqual(response.status_code, 400)

    def test_confirmation_changes_email(self):
        token = generate_email_change_token(self.user, "wen3xxx@gmail.com")
        response = self.client.post(
            "/api/confirm-email-change/", {"token": token}, format="json"
        )
        self.assertEqual(response.status_code, 200)
        self.user.refresh_from_db()
        self.assertEqual(self.user.email, "wen3xxx@gmail.com")
        self.assertTrue(self.user.is_email_verified)

    def test_confirmation_token_cannot_be_used_by_another_user(self):
        token = generate_email_change_token(self.user, "wen3xxx@gmail.com")
        other_access, _ = jwt_for(self.other)
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {other_access}")

        response = self.client.post(
            "/api/confirm-email-change/", {"token": token}, format="json"
        )
        self.assertEqual(response.status_code, 400)
        self.user.refresh_from_db()
        self.assertEqual(self.user.email, "wen3x@gmail.com")

    def test_invalid_confirmation_token_is_rejected(self):
        response = self.client.post(
            "/api/confirm-email-change/", {"token": "invalid"}, format="json"
        )
        self.assertEqual(response.status_code, 400)

    def test_expired_confirmation_token_is_rejected(self):
        with patch("users.views.verify_email_change_token", return_value=None):
            response = self.client.post(
                "/api/confirm-email-change/", {"token": "expired"}, format="json"
            )
        self.assertEqual(response.status_code, 400)

    @override_settings(EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend")
    def test_email_change_task_sends_confirmation_to_new_address(self):
        send_email_change_confirmation(self.user.pk, "wen3xxx@gmail.com")
        self.assertEqual(len(mail.outbox), 1)
        self.assertEqual(mail.outbox[0].to, ["wen3xxx@gmail.com"])
        self.assertIn("token", mail.outbox[0].body.lower())

    def test_email_change_requires_authentication(self):
        self.client.credentials()
        response = self.client.post(
            "/api/change-email/",
            {"new_email": "wen3xxx@gmail.com"},
            format="json",
        )
        self.assertIn(response.status_code, (401, 403))
