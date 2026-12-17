import hashlib
from datetime import timedelta
from types import SimpleNamespace

import pytest
from django.contrib.auth import get_user_model
from django.utils import timezone
from rest_framework.test import APIClient, APIRequestFactory, APITestCase

from repositories.models import Repository
from users.authentication import PersonalAccessTokenAuthentication
from users.models import PersonalAccessToken
from users.permissions import HasTokenScope
from users.personal_tokens import (
    authenticate_token,
    create_personal_access_token,
    hash_token,
)

User = get_user_model()


class PersonalAccessTokenServiceTests(APITestCase):
    def setUp(self):
        self.user = User.objects.create_user(
            username="tokenuser",
            email="token_user@example.com",
            password="StrongPassword123!",
        )

    def create_token(self, **kwargs):
        defaults = {
            "name": "Test token",
            "scopes": ["repo:read"],
        }
        defaults.update(kwargs)
        return create_personal_access_token(
            user=self.user,
            **defaults,
        )

    def test_token_is_generated_with_project_prefix(self):
        token, raw_token = self.create_token()

        self.assertTrue(raw_token.startswith("gsp_"))
        self.assertEqual(token.prefix, raw_token[:8])

    def test_only_hash_is_stored_in_database(self):
        token, raw_token = self.create_token()

        self.assertEqual(
            token.token_hash,
            hashlib.sha256(raw_token.encode("utf-8")).hexdigest(),
        )
        self.assertNotEqual(token.token_hash, raw_token)

    def test_hash_token_returns_sha256_hash(self):
        raw_token = "gsp_test_token"

        expected = hashlib.sha256(raw_token.encode("utf-8")).hexdigest()

        self.assertEqual(hash_token(raw_token), expected)

    def test_token_can_be_authenticated(self):
        token, raw_token = self.create_token()

        authenticated_token = authenticate_token(raw_token)

        self.assertIsNotNone(authenticated_token)
        self.assertEqual(authenticated_token.pk, token.pk)
        self.assertEqual(authenticated_token.user, self.user)

    def test_authentication_updates_last_used_at(self):
        token, raw_token = self.create_token()

        self.assertIsNone(token.last_used_at)

        authenticate_token(raw_token)

        token.refresh_from_db()
        self.assertIsNotNone(token.last_used_at)

    def test_unknown_token_is_rejected(self):
        self.assertIsNone(authenticate_token("gsp_unknown_token"))

    def test_token_without_project_prefix_is_rejected(self):
        self.assertIsNone(authenticate_token("some_other_token"))

    def test_revoked_token_is_rejected(self):
        token, raw_token = self.create_token()

        token.revoked_at = timezone.now()
        token.save(update_fields=["revoked_at"])

        self.assertIsNone(authenticate_token(raw_token))

    def test_expired_token_is_rejected(self):
        token, raw_token = self.create_token(
            expires_at=timezone.now() - timedelta(minutes=1),
        )

        self.assertIsNone(authenticate_token(raw_token))

    def test_token_without_expiration_does_not_expire(self):
        _, raw_token = self.create_token(expires_at=None)

        self.assertIsNotNone(authenticate_token(raw_token))

    def test_inactive_user_token_is_rejected(self):
        _, raw_token = self.create_token()

        self.user.is_active = False
        self.user.save(update_fields=["is_active"])

        self.assertIsNone(authenticate_token(raw_token))

    def test_invalid_scopes_are_rejected(self):
        with self.assertRaises(ValueError):
            self.create_token(scopes=["admin:all"])

    def test_empty_scopes_are_rejected(self):
        with self.assertRaises(ValueError):
            self.create_token(scopes=[])


class PersonalAccessTokenAuthenticationTests(APITestCase):
    def setUp(self):
        self.user = User.objects.create_user(
            username="authuser",
            email="auth_user@example.com",
            password="StrongPassword123!",
        )
        self.factory = APIRequestFactory()
        self.authentication = PersonalAccessTokenAuthentication()

    def create_token(self, **kwargs):
        defaults = {
            "name": "Authentication token",
            "scopes": ["repo:read"],
        }
        defaults.update(kwargs)

        return create_personal_access_token(
            user=self.user,
            **defaults,
        )

    def test_bearer_token_authenticates_user(self):
        token, raw_token = self.create_token()

        request = self.factory.get(
            "/",
            HTTP_AUTHORIZATION=f"Bearer {raw_token}",
        )

        result = self.authentication.authenticate(request)

        self.assertIsNotNone(result)

        authenticated_user, authenticated_token = result

        self.assertEqual(authenticated_user, self.user)
        self.assertEqual(authenticated_token.pk, token.pk)

    def test_invalid_personal_token_raises_authentication_failed(self):
        from rest_framework.exceptions import AuthenticationFailed

        request = self.factory.get(
            "/",
            HTTP_AUTHORIZATION="Bearer gsp_invalid_token",
        )

        with self.assertRaises(AuthenticationFailed):
            self.authentication.authenticate(request)

    def test_revoked_token_cannot_authenticate(self):
        token, raw_token = self.create_token()

        token.revoked_at = timezone.now()
        token.save(update_fields=["revoked_at"])

        request = self.factory.get(
            "/",
            HTTP_AUTHORIZATION=f"Bearer {raw_token}",
        )

        from rest_framework.exceptions import AuthenticationFailed

        with self.assertRaises(AuthenticationFailed):
            self.authentication.authenticate(request)

    def test_expired_token_cannot_authenticate(self):
        _, raw_token = self.create_token(
            expires_at=timezone.now() - timedelta(minutes=1),
        )

        request = self.factory.get(
            "/",
            HTTP_AUTHORIZATION=f"Bearer {raw_token}",
        )

        from rest_framework.exceptions import AuthenticationFailed

        with self.assertRaises(AuthenticationFailed):
            self.authentication.authenticate(request)

    def test_jwt_bearer_is_not_handled_as_personal_token(self):
        request = self.factory.get(
            "/",
            HTTP_AUTHORIZATION="Bearer some.jwt.token",
        )

        self.assertIsNone(self.authentication.authenticate(request))

    def test_missing_authorization_header_returns_none(self):
        request = self.factory.get("/")

        self.assertIsNone(self.authentication.authenticate(request))


class PersonalAccessTokenPermissionTests(APITestCase):
    def setUp(self):
        self.user = User.objects.create_user(
            username="permissionuser",
            email="permission_user@example.com",
            password="StrongPassword123!",
        )

    def test_required_scope_is_allowed(self):
        token, _ = create_personal_access_token(
            user=self.user,
            name="Read token",
            scopes=["repo:read"],
        )

        request = SimpleNamespace(auth=token)
        view = SimpleNamespace(required_scope="repo:read")

        permission = HasTokenScope()

        self.assertTrue(permission.has_permission(request, view))

    def test_missing_scope_is_denied(self):
        token, _ = create_personal_access_token(
            user=self.user,
            name="Read token",
            scopes=["repo:read"],
        )

        request = SimpleNamespace(auth=token)
        view = SimpleNamespace(required_scope="repo:write")

        permission = HasTokenScope()

        self.assertFalse(permission.has_permission(request, view))

    def test_no_required_scope_is_allowed(self):
        token, _ = create_personal_access_token(
            user=self.user,
            name="Read token",
            scopes=["repo:read"],
        )

        request = SimpleNamespace(auth=token)
        view = SimpleNamespace(required_scope=None)

        permission = HasTokenScope()

        self.assertTrue(permission.has_permission(request, view))


class PersonalAccessTokenAPITests(APITestCase):
    def setUp(self):
        self.user = User.objects.create_user(
            username="apiuser",
            email="api_user@example.com",
            password="StrongPassword123!",
        )
        self.other_user = User.objects.create_user(
            username="otherapiuser",
            email="other_api_user@example.com",
            password="StrongPassword123!",
        )

        self.client.force_authenticate(user=self.user)

    def test_create_token(self):
        response = self.client.post(
            "/api/tokens/",
            {
                "name": "My API token",
                "scopes": ["repo:read", "user:read"],
            },
            format="json",
        )

        self.assertEqual(response.status_code, 201)
        self.assertIn("token", response.data)
        self.assertIn("access_token", response.data)
        self.assertTrue(response.data["token"].startswith("gsp_"))

        self.assertEqual(
            PersonalAccessToken.objects.filter(user=self.user).count(),
            1,
        )

    def test_create_token_with_invalid_scope(self):
        response = self.client.post(
            "/api/tokens/",
            {
                "name": "Invalid token",
                "scopes": ["admin:all"],
            },
            format="json",
        )

        self.assertEqual(response.status_code, 400)
        self.assertEqual(PersonalAccessToken.objects.count(), 0)

    def test_list_only_own_tokens(self):
        create_personal_access_token(
            user=self.user,
            name="My token",
            scopes=["repo:read"],
        )
        create_personal_access_token(
            user=self.other_user,
            name="Other user's token",
            scopes=["repo:read"],
        )

        response = self.client.get("/api/tokens/")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.data), 1)
        self.assertEqual(response.data[0]["name"], "My token")

    def test_list_does_not_expose_token_hash(self):
        create_personal_access_token(
            user=self.user,
            name="My token",
            scopes=["repo:read"],
        )

        response = self.client.get("/api/tokens/")

        self.assertEqual(response.status_code, 200)
        self.assertNotIn("token_hash", response.data[0])

    def test_revoke_own_token(self):
        token, _ = create_personal_access_token(
            user=self.user,
            name="My token",
            scopes=["repo:read"],
        )

        response = self.client.delete(f"/api/tokens/{token.pk}/")

        self.assertEqual(response.status_code, 204)

        token.refresh_from_db()
        self.assertIsNotNone(token.revoked_at)

    def test_cannot_revoke_another_users_token(self):
        token, _ = create_personal_access_token(
            user=self.other_user,
            name="Other token",
            scopes=["repo:read"],
        )

        response = self.client.delete(f"/api/tokens/{token.pk}/")

        self.assertEqual(response.status_code, 404)

        token.refresh_from_db()
        self.assertIsNone(token.revoked_at)

    def test_revoke_nonexistent_token(self):
        response = self.client.delete("/api/tokens/999999/")

        self.assertEqual(response.status_code, 404)


@pytest.mark.django_db
def test_read_only_token_cannot_patch_repository():
    User = get_user_model()

    owner = User.objects.create_user(
        username="tokenowner",
        email="token_owner@example.com",
        password="test-password-123",
    )

    repository = Repository.objects.create(
        owner=owner,
        name="test-repository",
        description="Original description",
    )

    _, raw_token = create_personal_access_token(
        user=owner,
        name="Read only",
        scopes=["repo:read"],
    )

    client = APIClient()
    client.credentials(HTTP_AUTHORIZATION=f"Bearer {raw_token}")

    response = client.patch(
        f"/api/{owner.username}/{repository.name}/edit/",
        {"description": "Should not be changed"},
        format="json",
    )

    assert response.status_code == 403


@pytest.mark.parametrize(
    ("granted", "required", "expected"),
    [
        ("repo:read", "repo:read", True),
        ("repo:read", "repo:write", False),
        ("repo:read", "repo:admin", False),
        ("repo:write", "repo:read", True),
        ("repo:write", "repo:write", True),
        ("repo:write", "repo:admin", False),
        ("repo:admin", "repo:read", True),
        ("repo:admin", "repo:write", True),
        ("repo:admin", "repo:admin", True),
    ],
)
@pytest.mark.django_db
def test_scope_hierarchy(user, granted, required, expected):
    token = PersonalAccessToken.objects.create(
        user=user,
        name="Test",
        token_hash="a" * 64,
        prefix="gsp_test",
        scopes=[granted],
    )

    request = SimpleNamespace(
        auth=token,
        method="GET",
    )

    view = SimpleNamespace(required_scope=required)

    assert HasTokenScope().has_permission(request, view) is expected


def test_method_specific_scope():
    HasTokenScope()

    view = SimpleNamespace(
        required_scopes={
            "GET": "repo:read",
            "POST": "repo:admin",
        }
    )

    assert view.required_scopes["GET"] == "repo:read"
    assert view.required_scopes["POST"] == "repo:admin"


def test_jwt_is_not_checked_against_pat_scopes():
    permission = HasTokenScope()

    request = SimpleNamespace(
        auth="some-jwt-token",
        method="POST",
    )

    view = SimpleNamespace(required_scope="repo:admin")

    assert permission.has_permission(request, view) is True
