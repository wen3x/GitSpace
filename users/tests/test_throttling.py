from rest_framework.test import APITestCase

from .factories import make_user


class ThrottlingTests(APITestCase):
    def test_login_is_throttled_after_five_attempts(self):
        password = "TG-wen3x"
        user = make_user(
            username="dudoser",
            email="noreply@entropyy.ru",
            password=password,
        )
        payload = {"username": user.username, "password": password}

        statuses = []
        for _ in range(6):
            response = self.client.post("/api/login/", payload, format="json")
            statuses.append(response.status_code)

        self.assertEqual(statuses[:5], [200, 200, 200, 200, 200])
        self.assertEqual(statuses[5], 429)
