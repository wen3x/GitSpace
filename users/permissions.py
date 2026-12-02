from rest_framework.permissions import BasePermission

from .models import PersonalAccessToken


class HasTokenScope(BasePermission):
    message = "Your personal access token does not have the required scope."

    def has_permission(self, request, view):
        required_scope = getattr(view, "required_scope", None)
        if required_scope is None:
            return True

        token = request.auth

        if not isinstance(token, PersonalAccessToken):
            return True

        return required_scope in token.scopes
