from django.core.exceptions import ValidationError

REVERSED_USERNAMES = {
    "admin",
    "api",
    "settings",
    "new",
}


def validate_reversed_username(value):
    if value.lower() in REVERSED_USERNAMES:
        raise ValidationError("This username is reversed.", code="reversed_username")
