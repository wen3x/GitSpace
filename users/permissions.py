from rest_framework.permissions import BasePermission

from .models import PersonalAccessToken

SCOPE_IMPLICATIONS = {
    "repo:read": {"repo:read"},
    "repo:write": {"repo:read", "repo:write"},
    "repo:admin": {"repo:read", "repo:write", "repo:admin"},
    "user:read": {"user:read"},
}


class HasTokenScope(BasePermission):
    message = "Your personal access token does not have the required scope."

    def has_permission(self, request, view):
        required_scopes = getattr(view, "required_scopes", None)

        if required_scopes is not None:
            required_scope = required_scopes.get(request.method)
        else:
            required_scope = getattr(view, "required_scope", None)

        if required_scope is None:
            return True

        token = request.auth

        # JWT and Session Authentication not use PAT scopes.
        if not isinstance(token, PersonalAccessToken):
            return True

        granted_scopes = set()

        for scope in token.scopes:
            granted_scopes.update(SCOPE_IMPLICATIONS.get(scope, {scope}))

        return required_scope in granted_scopes
