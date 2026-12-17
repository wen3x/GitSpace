from django.contrib.auth.models import AbstractUser
from django.core.validators import RegexValidator
from django.db import models
from django.db.models import Q
from django.db.models.functions import Lower

from .managers import CaseInsensitiveUserManager


class User(AbstractUser):
    username = models.CharField(
        max_length=30,
        validators=[
            RegexValidator(
                regex=r"^[a-zA-Z0-9-]+$",
                message=(
                    "Username can contain only Latin letters, numbers and hyphens."
                ),
            ),
        ],
    )

    email = models.EmailField(
        unique=True,
        blank=False,
    )

    avatar = models.ImageField(
        upload_to="avatars/",
        blank=True,
        null=True,
    )

    bio = models.TextField(
        max_length=500,
        blank=True,
    )

    is_email_verified = models.BooleanField(
        default=False,
    )

    objects = CaseInsensitiveUserManager()

    class Meta:
        ordering = ["-date_joined"]

        constraints = [
            models.UniqueConstraint(
                Lower("username"),
                name="unique_username_ci",
            ),
            models.CheckConstraint(
                condition=Q(username__regex=r"^[a-zA-Z0-9-]+$"),
                name="username_valid_characters",
            ),
        ]

    def __str__(self):
        return self.username


class PersonalAccessToken(models.Model):
    SCOPES = (
        "repo:read",
        "repo:write",
        "repo:admin",
        "user:read",
    )

    user = models.ForeignKey(
        User,
        on_delete=models.CASCADE,
        related_name="personal_access_tokens",
    )
    name = models.CharField(max_length=100)
    token_hash = models.CharField(max_length=64, unique=True)
    prefix = models.CharField(max_length=8)
    scopes = models.JSONField(default=list)
    expires_at = models.DateTimeField(null=True, blank=True)
    last_used_at = models.DateTimeField(null=True, blank=True)
    revoked_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.name} ({self.prefix})"
