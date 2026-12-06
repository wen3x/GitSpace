from rest_framework.permissions import SAFE_METHODS, BasePermission

from .models import Collaborator, CollaboratorRole, Repository

ROLE_PRIORITY = {
    CollaboratorRole.READ: 1,
    CollaboratorRole.WRITE: 2,
    CollaboratorRole.ADMIN: 3,
    "OWNER": 4,
}


def get_role(user, repo):
    # Anon user
    if not user or not user.is_authenticated:
        if repo.visibility == Repository.Visibility.PUBLIC:
            return CollaboratorRole.READ
        return None

    # Repo owner
    if repo.owner_id == user.id:
        return "OWNER"

    # Checking whether the user is in collaborators list
    collaborator = Collaborator.objects.filter(user=user, repository=repo).first()

    if collaborator:
        return collaborator.role

    # Public repo
    if repo.visibility == Repository.Visibility.PUBLIC:
        return CollaboratorRole.READ

    return None


def can_read(user, repo):
    role = get_role(user, repo)
    return (
        role is not None and ROLE_PRIORITY[role] >= ROLE_PRIORITY[CollaboratorRole.READ]
    )


def can_write(user, repo):
    role = get_role(user, repo)
    return (
        role is not None
        and ROLE_PRIORITY[role] >= ROLE_PRIORITY[CollaboratorRole.WRITE]
    )


def can_admin(user, repo):
    role = get_role(user, repo)
    return (
        role is not None
        and ROLE_PRIORITY[role] >= ROLE_PRIORITY[CollaboratorRole.ADMIN]
    )


class Repo_Permission(BasePermission):
    def has_permission(self, request, view):
        if request.method in SAFE_METHODS:
            return True

        return request.user and request.user.is_authenticated

    def has_object_permission(self, request, view, obj):
        if obj.is_archived and request.method not in SAFE_METHODS:
            return False

        if request.method in SAFE_METHODS:
            return can_read(request.user, obj)

        admin_actions = {
            "destroy",
            "manage_collaborators",
            "change_visibility",
        }

        if getattr(view, "action", None) in admin_actions:
            return can_admin(request.user, obj)

        return can_write(request.user, obj)
