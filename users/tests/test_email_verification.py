from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.core import mail
from django.test import override_settings
from rest_framework.test import APITestCase

from users.tasks import send_verification_email
from users.tokens import generate_verification_token

from .factories import make_user

User = get_user_model()


class EmailVerificationTests(APITestCase):
    def setUp(self):
        self.user = make_user(
            username="cho-to", email="nuuu-chtoto@chto.to", is_email_verified=False
        )

    def test_valid_token_verifies_email(self):
        token = generate_verification_token(self.user)
        response = self.client.post(
            "/api/verify-email/", {"token": token}, format="json"
        )

        self.assertEqual(response.status_code, 200)
        self.user.refresh_from_db()
        self.assertTrue(self.user.is_email_verified)

    def test_invalid_token_is_rejected(self):
        response = self.client.post(
            "/api/verify-email/", {"token": "not-a-valid-token"}, format="json"
        )
        self.assertEqual(response.status_code, 400)
        self.user.refresh_from_db()
        self.assertFalse(self.user.is_email_verified)

    def test_expired_token_is_rejected(self):
        with patch("users.views.verify_verification_token", return_value=None):
            response = self.client.post(
                "/api/verify-email/", {"token": "expired-token"}, format="json"
            )
        self.assertEqual(response.status_code, 400)

    def test_token_for_nonexistent_user_is_rejected(self):
        from users.tokens import signer

        token = signer.sign("99999999")
        response = self.client.post(
            "/api/verify-email/", {"token": token}, format="json"
        )
        self.assertEqual(response.status_code, 400)

    def test_verification_endpoint_is_public(self):
        token = generate_verification_token(self.user)
        response = self.client.post(
            "/api/verify-email/", {"token": token}, format="json"
        )
        self.assertEqual(response.status_code, 200)

    @patch("users.views.send_verification_email.delay")
    def test_resend_verification_returns_generic_response(self, send_task):
        with self.captureOnCommitCallbacks(execute=True):
            response = self.client.post(
                "/api/resend-verification/",
                {"email": self.user.email},
                format="json",
            )

        self.assertEqual(response.status_code, 200)
        send_task.assert_called_once_with(self.user.pk)

    @patch("users.views.send_verification_email.delay")
    def test_resend_for_unknown_email_does_not_disclose_account_existence(
        self, send_task
    ):
        response = self.client.post(
            "/api/resend-verification/",
            {"email": "unknown@example.com"},
            format="json",
        )
        self.assertEqual(response.status_code, 200)
        send_task.assert_not_called()

    @override_settings(EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend")
    def test_verification_task_sends_email_to_user(self):
        send_verification_email(self.user.pk)
        self.assertEqual(len(mail.outbox), 1)
        self.assertEqual(mail.outbox[0].to, [self.user.email])
        self.assertIn("token", mail.outbox[0].body.lower())

    def test_verification_task_ignores_deleted_user(self):
        send_verification_email(99999999)
