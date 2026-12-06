import pytest
from django.contrib.auth import get_user_model
from django.utils import timezone
from rest_framework.test import APIClient

from repositories.models import Collaborator, CollaboratorRole, Repository

User = get_user_model()

pytestmark = pytest.mark.django_db


@pytest.fixture
def users():
    return {
        "owner": User.objects.create_user(
            username="owner",
            email="owner@example.com",
            password="password123123",
        ),
        "read": User.objects.create_user(
            username="read",
            email="read@example.com",
            password="password123123",
        ),
        "write": User.objects.create_user(
            username="write",
            email="write@example.com",
            password="password123123",
        ),
        "admin": User.objects.create_user(
            username="admin",
            email="admin@example.com",
            password="password123123",
        ),
        "outsider": User.objects.create_user(
            username="outsider",
            email="outsider@example.com",
            password="password123",
        ),
    }


@pytest.fixture
def repository(users):
    return Repository.objects.create(
        owner=users["owner"],
        name="GitSpace",
        visibility=Repository.Visibility.PRIVATE,
    )


@pytest.fixture
def clients():
    return APIClient()


def add_collaborator(repository, user, role):
    return Collaborator.objects.create(
        repository=repository,
        user=user,
        role=role,
    )


def repo_url(repository):
    return f"/api/{repository.owner.username}/{repository.name}/"


@pytest.mark.parametrize(
    ("visibility", "actor", "expected_status"),
    [
        ("public", "anonymous", 200),
        ("public", "outsider", 200),
        ("public", "read", 200),
        ("public", "write", 200),
        ("public", "admin", 200),
        ("public", "owner", 200),
        ("private", "anonymous", 401),
        ("private", "outsider", 403),
        ("private", "read", 200),
        ("private", "write", 200),
        ("private", "admin", 200),
        ("private", "owner", 200),
    ],
)
def test_repository_read_acess(
    users, repository, clients, visibility, actor, expected_status
):
    repository.visibility = visibility
    repository.save(update_fields=["visibility"])

    if actor in {"read", "write", "admin"}:
        add_collaborator(
            repository,
            users[actor],
            {
                "read": CollaboratorRole.READ,
                "write": CollaboratorRole.WRITE,
                "admin": CollaboratorRole.ADMIN,
            }[actor],
        )

    if actor != "anonymous":
        clients.force_authenticate(user=users[actor])

    response = clients.get(repo_url(repository))

    assert response.status_code == expected_status


@pytest.mark.parametrize(
    ("role", "excepted_status"),
    [
        (CollaboratorRole.READ, 403),
        (CollaboratorRole.WRITE, 200),
        (CollaboratorRole.ADMIN, 200),
    ],
)
def test_collaborator_patch_permissions(
    users, repository, clients, role, excepted_status
):
    add_collaborator(repository, users["read"], role)
    clients.force_authenticate(user=users["read"])

    response = clients.patch(
        f"{repo_url(repository)}edit/",
        {"description": "Updated description"},
        format="json",
    )

    assert response.status_code == excepted_status


@pytest.mark.parametrize(
    "role",
    [
        CollaboratorRole.READ,
        CollaboratorRole.WRITE,
        CollaboratorRole.ADMIN,
    ],
)
def test_collaborator_cannot_delete_repository(users, repository, clients, role):
    add_collaborator(repository, users["read"], role)
    clients.force_authenticate(user=users["read"])

    response = clients.delete(f"{repo_url(repository)}delete/")

    assert response.status_code == 403
    repository.refresh_from_db()
    assert repository.deleted_at is None


def test_owner_can_soft_delete_repository(users, repository, clients):
    clients.force_authenticate(user=users["owner"])

    response = clients.delete(
        f"{repo_url(repository)}delete/",
        {
            "confirmation": f"{repository.owner.username}/{repository.name}",
        },
        format="json",
    )

    assert response.status_code == 204

    repository.refresh_from_db()
    assert repository.deleted_at is not None


@pytest.mark.parametrize(
    "actor",
    ["owner", "outsider", "read", "write", "admin"],
)
def test_soft_deleted_repository_is_unavaible(users, repository, clients, actor):
    repository.deleted_at = timezone.now()
    repository.save(update_fields=["deleted_at"])

    if actor in {"read", "write", "admin"}:
        add_collaborator(
            repository,
            users[actor],
            {
                "read": CollaboratorRole.READ,
                "write": CollaboratorRole.WRITE,
                "admin": CollaboratorRole.ADMIN,
            }[actor],
        )

    clients.force_authenticate(user=users[actor])

    response = clients.get(repo_url(repository))

    assert response.status_code == 404


def test_repositorty_name_lookup_is_case_insensitive(users, repository, clients):
    clients.force_authenticate(user=users["owner"])

    response = clients.get(f"/api/{users['owner'].username}/gItSpAcE/")

    assert response.status_code == 200


@pytest.mark.django_db
def test_archived_repository_is_read_only(api_client, repository, user):
    repository.is_archived = True
    repository.save(update_fields=["is_archived"])

    api_client.force_authenticate(user=user)

    api_client.patch(
        f"/api/{repository.owner.username}/{repository.name}/edit/",
        {"description": "Should not update"},
        format="json",
    )

    repository.refresh_from_db()


def test_owner_can_archive_repository(users, repository, clients):
    clients.force_authenticate(user=users["owner"])

    response = clients.post(f"{repo_url(repository)}archive/")

    assert response.status_code == 200
    repository.refresh_from_db()
    assert repository.is_archived is True


def test_admin_can_unarchive_repository(users, repository, clients):
    repository.is_archived = True
    repository.save(update_fields=["is_archived"])
    add_collaborator(repository, users["admin"], CollaboratorRole.ADMIN)

    clients.force_authenticate(user=users["admin"])

    response = clients.delete(f"{repo_url(repository)}archive/")

    assert response.status_code == 200
    repository.refresh_from_db()
    assert repository.is_archived is False


def test_write_collaborator_cannot_archive_repository(users, repository, clients):
    add_collaborator(repository, users["write"], CollaboratorRole.WRITE)
    clients.force_authenticate(user=users["write"])

    response = clients.post(f"{repo_url(repository)}archive/")

    assert response.status_code == 403
    repository.refresh_from_db()
    assert repository.is_archived is False


def test_archived_repository_is_read_only_second(users, repository, clients):
    repository.is_archived = True
    repository.save(update_fields=["is_archived"])
    clients.force_authenticate(user=users["owner"])

    response = clients.patch(
        f"{repo_url(repository)}edit/",
        {"description": "Should not update"},
        format="json",
    )

    repository.refresh_from_db()
    assert response.status_code == 403
    assert repository.description != "Should not update"


def test_archived_repository_collaborators_cannot_be_modified(
    users, repository, clients
):
    clients.force_authenticate(user=users["owner"])
    repository.is_archived = True
    repository.save(update_fields=["is_archived"])

    response = clients.post(
        f"{repo_url(repository)}collaborators/",
        {"username": "read", "role": "READ"},
        format="json",
    )

    assert response.status_code == 403
    assert not Collaborator.objects.filter(
        repository=repository,
        user=users["read"],
    ).exists()


def test_owner_can_transfer_repository(users, repository, clients):
    clients.force_authenticate(user=users["owner"])

    response = clients.post(
        f"{repo_url(repository)}transfer/",
        {
            "new_owner": users["admin"].username,
            "confirmation": repository.name,
        },
        format="json",
    )

    assert response.status_code == 200

    repository.refresh_from_db()
    assert repository.owner == users["admin"]
    assert repository.name == "GitSpace"


def test_transfer_requires_exact_repository_name(users, repository, clients):
    clients.force_authenticate(user=users["owner"])

    response = clients.post(
        f"{repo_url(repository)}transfer/",
        {
            "new_owner": users["admin"].username,
            "confirmation": "gitspace",
        },
        format="json",
    )

    assert response.status_code == 400

    repository.refresh_from_db()
    assert repository.owner == users["owner"]


def test_non_owner_cannot_transfer_repository(users, repository, clients):
    add_collaborator(repository, users["admin"], CollaboratorRole.ADMIN)
    clients.force_authenticate(user=users["admin"])

    response = clients.post(
        f"{repo_url(repository)}transfer/",
        {
            "new_owner": users["write"].username,
            "confirmation": repository.name,
        },
        format="json",
    )

    assert response.status_code == 403

    repository.refresh_from_db()
    assert repository.owner == users["owner"]


def test_transfer_rejects_name_conflict(users, repository, clients):
    Repository.objects.create(
        owner=users["admin"],
        name=repository.name,
    )

    clients.force_authenticate(user=users["owner"])

    response = clients.post(
        f"{repo_url(repository)}transfer/",
        {
            "new_owner": users["admin"].username,
            "confirmation": repository.name,
        },
        format="json",
    )

    assert response.status_code == 409

    repository.refresh_from_db()
    assert repository.owner == users["owner"]


def test_archived_repository_cannot_be_transferred(users, repository, clients):
    repository.is_archived = True
    repository.save(update_fields=["is_archived"])
    clients.force_authenticate(user=users["owner"])

    response = clients.post(
        f"{repo_url(repository)}transfer/",
        {
            "new_owner": users["admin"].username,
            "confirmation": repository.name,
        },
        format="json",
    )

    assert response.status_code == 403

    repository.refresh_from_db()
    assert repository.owner == users["owner"]


def test_delete_requires_exact_full_name(users, repository, clients):
    clients.force_authenticate(user=users["owner"])

    response = clients.delete(
        f"{repo_url(repository)}delete/",
        {"confirmation": "owner/gitspace"},
        format="json",
    )

    assert response.status_code == 400

    repository.refresh_from_db()
    assert repository.deleted_at is None


def test_delete_requires_confirmation(users, repository, clients):
    clients.force_authenticate(user=users["owner"])

    response = clients.delete(
        f"{repo_url(repository)}delete/",
        format="json",
    )

    assert response.status_code == 400

    repository.refresh_from_db()
    assert repository.deleted_at is None


def test_non_owner_cannot_soft_delete_repository(users, repository, clients):
    add_collaborator(repository, users["admin"], CollaboratorRole.ADMIN)
    clients.force_authenticate(user=users["admin"])

    response = clients.delete(
        f"{repo_url(repository)}delete/",
        {
            "confirmation": f"{repository.owner.username}/{repository.name}",
        },
        format="json",
    )

    assert response.status_code == 403

    repository.refresh_from_db()
    assert repository.deleted_at is None
