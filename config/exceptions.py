from rest_framework.exceptions import ValidationError
from rest_framework.views import exception_handler


def custom_exception_handler(exc, context):
    response = exception_handler(exc, context)
    if response is None:
        return None

    error_code = getattr(exc, "default_code", "error")

    if isinstance(exc, ValidationError):
        error_code = "validation_error"

    data = response.data

    if isinstance(exc, ValidationError):
        errors = data
        detail = "Validation failed"

    else:
        errors = {}

        if isinstance(data, dict):
            detail = data.get("detail", str(exc))
            error_code = data.get("code", error_code)
        else:
            detail = str(data)

    response.data = {
        "code": str(error_code),
        "detail": str(detail),
        "errors": errors,
    }

    return response
