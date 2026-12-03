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
