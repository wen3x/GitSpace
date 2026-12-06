import pytest
from django.contrib.auth import get_user_model
from rest_framework.test import APIClient

from repositories.models import Collaborator, CollaboratorRole, Repository

User = get_user_model()


pytestmark = pytest.mark.django_db


@pytest.fixture
def setup_collaborators():
    owner = User.objects.create_user(
        username="owner",
        email="owner@example.com",
        password="password123123",
    )
    admin = User.objects.create_user(
        username="admin",
        email="admin@example.com",
        password="password123123",
    )
    member = User.objects.create_user(
        username="member",
        email="member@example.com",
        password="password123123",
    )

    repository = Repository.objects.create(
        owner=owner,
        name="GitSpace",
        visibility=Repository.Visibility.PRIVATE,
    )

    Collaborator.objects.create(
        repository=repository, user=admin, role=CollaboratorRole.ADMIN
    )

    return owner, admin, member, repository


def collaborators_url(repository):
    return f"/api/{repository.owner.username}/{repository.name}/collaborators/"


def test_owner_can_add_collaborator(setup_collaborators):
    owner, admin, member, repository = setup_collaborators
    client = APIClient()
    client.force_authenticate(user=owner)

    response = client.post(
        collaborators_url(repository),
        {"username": member.username, "role": "READ"},
        format="json",
    )

    assert response.status_code == 201
    assert Collaborator.objects.filter(
        repository=repository,
        user=member,
        role=CollaboratorRole.READ,
    ).exists()


def test_owner_can_change_collaborator_role(setup_collaborators):
    owner, admin, member, repository = setup_collaborators
    client = APIClient()
    client.force_authenticate(user=owner)

    client.post(
        collaborators_url(repository),
        {"username": member.username, "role": "READ"},
        format="json",
    )
    response = client.post(
        collaborators_url(repository),
        {"username": member.username, "role": "WRITE"},
        format="json",
    )

    assert response.status_code == 200
    assert (
        Collaborator.objects.get(
            repository=repository,
            user=member,
        ).role
        == CollaboratorRole.WRITE
    )


def test_owner_can_remove_collaborator(setup_collaborators):
    owner, admin, member, repository = setup_collaborators
    client = APIClient()
    client.force_authenticate(user=owner)

    Collaborator.objects.create(
        repository=repository,
        user=member,
        role=CollaboratorRole.WRITE,
    )

    response = client.delete(
        collaborators_url(repository),
        {"username": member.username},
        format="json",
    )

    assert response.status_code == 204
    assert not Collaborator.objects.filter(
        repository=repository,
        user=member,
    ).exists()


def test_owner_cannot_be_added_as_collaborator(setup_collaborators):
    owner, admin, member, repository = setup_collaborators
    client = APIClient()
    client.force_authenticate(user=owner)

    response = client.post(
        collaborators_url(repository),
        {"username": owner.username, "role": "READ"},
        format="json",
    )

    assert response.status_code == 400


def test_admin_cannot_change_owner_role(setup_collaborators):
    owner, admin, member, repository = setup_collaborators
    client = APIClient()
    client.force_authenticate(user=admin)

    response = client.post(
        collaborators_url(repository),
        {"username": owner.username, "role": "READ"},
        format="json",
    )

    assert response.status_code == 400


# def test_admin_cannot_grant_role_above_own(setup_collaborators):
#    owner, admin, member, repository = setup_collaborators
#    client = APIClient()
#    client.force_authenticate(user=admin)
#
#    response = client.post(
#        collaborators_url(repository),
#        {"username": member.username, "role": "ADMIN"},
#        format="json",
#    )
#
#    assert response.status_code == 403
