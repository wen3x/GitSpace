from django.conf import settings
from django.contrib.postgres.fields import ArrayField
from django.db import models
from django.db.models import F, Q
from django.db.models.functions import Lower

from .validators import (
    validate_repository_name,
    validate_repository_name_format,
    validate_topics,
)


class Repository(models.Model):
    class Visibility(models.TextChoices):
        PUBLIC = "public", "Public"
        PRIVATE = "private", "Private"

    owner = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="repositories",
    )

    name = models.CharField(
        max_length=100,
        validators=[
            validate_repository_name_format,
            validate_repository_name,
        ],
    )

    description = models.TextField(
        blank=True,
    )

    visibility = models.CharField(
        max_length=10,
        choices=Visibility.choices,
        default=Visibility.PRIVATE,
    )

    default_branch = models.CharField(
        max_length=255,
        default="main",
    )

    is_archived = models.BooleanField(
        default=False,
    )

    created_at = models.DateTimeField(
        auto_now_add=True,
    )

    deleted_at = models.DateTimeField(
        null=True,
        blank=True,
    )

    topics = ArrayField(
        models.CharField(max_length=35),
        default=list,
        blank=True,
        validators=[validate_topics],
    )

    class Meta:
        ordering = ["-created_at"]

        constraints = [
            models.UniqueConstraint(
                F("owner"),
                Lower("name"),
                condition=Q(deleted_at__isnull=True),
                name="unique_repository_name_per_owner_ci",
            ),
        ]

    def __str__(self):
        return f"{self.owner.username}/{self.name}"


class CollaboratorRole(models.TextChoices):
    READ = "READ", "Read"
    WRITE = "WRITE", "Write"
    ADMIN = "ADMIN", "Admin"


class Collaborator(models.Model):
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="collaborators"
    )

    repository = models.ForeignKey(
        Repository,
        on_delete=models.CASCADE,
    )

    role = models.CharField(
        max_length=5, choices=CollaboratorRole.choices, default=CollaboratorRole.READ
    )

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["repository", "user"], name="unique_repository_collaborator"
            )
        ]


class Star(models.Model):
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="repository_stars",
    )
    repository = models.ForeignKey(
        Repository,
        on_delete=models.CASCADE,
        related_name="stars",
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["user", "repository"],
                name="unique_user_repository_star",
            ),
        ]

    def __str__(self):
        return f"{self.user} starred {self.repository}"
