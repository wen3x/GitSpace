from django.core.exceptions import ValidationError
from django.core.validators import RegexValidator

validate_repository_name_format = RegexValidator(
    regex=r"^[A-Za-z0-9._-]+$",
    message=(
        "Repository name can contain only Latin letters, "
        "numbers, dots, underscores and hyphens."
    ),
    code="invalid_repository_name",
)


def validate_repository_name(value):
    if value in {".", ".."}:
        raise ValidationError(
            "Repository name cannot be '.' or '..'.",
            code="invalid_repository_name",
        )

    if value.lower().endswith(".git"):
        raise ValidationError(
            "Repository name cannot end with '.git'.",
            code="invalid_repository_name",
        )


def validate_topics(value):
    if len(value) > 20:
        raise ValidationError("A repository can have at most 20 topics.")

    for topic in value:
        if not isinstance(topic, str):
            raise ValidationError("Each topic must be a string.")

        if not topic:
            raise ValidationError("Topics cannot be empty.")

        if topic != topic.lower():
            raise ValidationError("Topics must be lowercase.")

        if len(topic) > 35:
            raise ValidationError("Each topic must be at most 35 characters long.")
