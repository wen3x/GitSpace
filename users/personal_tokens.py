import hashlib
import secrets

from django.utils import timezone

from .models import PersonalAccessToken

TOKEN_PREFIX = "gsp_"


def hash_token(raw_token):
    return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()


def generate_personal_access_token():
    return f"{TOKEN_PREFIX}{secrets.token_urlsafe(32)}"


def create_personal_access_token(
    user,
    name,
    scopes,
    expires_at=None,
):
    allowed_scopes = set(PersonalAccessToken.SCOPES)

    if not scopes or not set(scopes).issubset(allowed_scopes):
        raise ValueError("Invalid token scopes.")

    raw_token = generate_personal_access_token()

    token = PersonalAccessToken.objects.create(
        user=user,
        name=name,
        token_hash=hash_token(raw_token),
        prefix=raw_token[:8],
        scopes=list(set(scopes)),
        expires_at=expires_at,
    )

    return token, raw_token


def authenticate_token(raw_token):
    if not isinstance(raw_token, str) or not raw_token.startswith(TOKEN_PREFIX):
        return None

    token_hash = hash_token(raw_token)

    try:
        token = PersonalAccessToken.objects.select_related("user").get(
            token_hash=token_hash,
        )
    except PersonalAccessToken.DoesNotExist:
        return None
    if token.revoked_at is not None:
        return None
    if token.expires_at is not None and token.expires_at <= timezone.now():
        return None
    if not token.user.is_active:
        return None

    now = timezone.now()

    PersonalAccessToken.objects.filter(pk=token.pk).update(
        last_used_at=now,
    )
    token.last_used_at = now

    return token


def revoke_personal_access_token(token):
    if token.revoked_at is not None:
        return

    token.revoked_at = timezone.now()
    token.save(update_fields=["revoked_at"])
