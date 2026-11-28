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
                    "Username can contain only Latin letters, "
                    "numbers and hyphens."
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
                condition=Q(
                    username__regex=r"^[a-zA-Z0-9-]+$"
                ),
                name="username_valid_characters",
            ),
        ]

    def __str__(self):
        return self.username