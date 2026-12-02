from unittest.mock import patch

from django.contrib.auth import get_user_model
from rest_framework.test import APITestCase

User = get_user_model()


class RegistrationTests(APITestCase):
    url = "/api/register/"

    @patch("users.views.send_verification_email.delay")
    def test_registers_user_and_schedules_verification_email(self, send_task):
        payload = {
            "username": "newuser",
            "email": "newuser@example.com",
            "password": "N0tCommon!Passphrase_72",
        }

        with self.captureOnCommitCallbacks(execute=True):
            response = self.client.post(self.url, payload, format="json")

        self.assertEqual(response.status_code, 202)
        user = User.objects.get(username="newuser")
        self.assertFalse(user.is_email_verified)
        send_task.assert_called_once_with(user.pk)

    @patch("users.views.send_verification_email.delay")
    def test_duplicate_email_is_not_disclosed(self, send_task):
        User.objects.create_user(
            username="existing",
            email="taken@example.com",
            password="N0tCommon!Passphrase_72",
        )
        payload = {
            "username": "anotheruser",
            "email": "TAKEN@example.com",
            "password": "N0tCommon!Passphrase_72",
        }

        response = self.client.post(self.url, payload, format="json")

        self.assertEqual(response.status_code, 202)
        self.assertEqual(
            User.objects.filter(email__iexact="taken@example.com").count(), 1
        )
        send_task.assert_not_called()

    def test_duplicate_username_is_rejected(self):
        User.objects.create_user(
            username="existing",
            email="existing@example.com",
            password="N0tCommon!Passphrase_72",
        )
        response = self.client.post(
            self.url,
            {
                "username": "EXISTING",
                "email": "different@example.com",
                "password": "N0tCommon!Passphrase_72",
            },
            format="json",
        )
        self.assertEqual(response.status_code, 400)

    def test_reserved_username_is_rejected(self):
        response = self.client.post(
            self.url,
            {
                "username": "admin",
                "email": "admin-user@example.com",
                "password": "N0tCommon!Passphrase_72",
            },
            format="json",
        )
        self.assertEqual(response.status_code, 400)

    def test_weak_password_is_rejected(self):
        response = self.client.post(
            self.url,
            {
                "username": "weakpassworduser",
                "email": "weak@example.com",
                "password": "123",
            },
            format="json",
        )
        self.assertEqual(response.status_code, 400)

    def test_registration_requires_no_authentication(self):
        response = self.client.post(
            self.url,
            {
                "username": "anonymoususer",
                "email": "anonymous@example.com",
                "password": "N0tCommon!Passphrase_72",
            },
            format="json",
        )
        self.assertEqual(response.status_code, 202)
