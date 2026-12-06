import pytest
from django.contrib.auth import get_user_model
from rest_framework.test import APIClient

from repositories.models import Collaborator, CollaboratorRole, Repository, Star

User = get_user_model()


@pytest.fixture
def users():
    return {
        "owner": User.objects.create_user(
            username="owner",
            email="owner@example.com",
            password="pass",
        ),
        "reader": User.objects.create_user(
            username="reader",
            email="reader@example.com",
            password="pass",
        ),
        "outsider": User.objects.create_user(
            username="outsider",
            email="outsider@example.com",
            password="pass",
        ),
    }


@pytest.fixture
def repository(users):
    return Repository.objects.create(
        owner=users["owner"],
        name="GitSpace",
        visibility=Repository.Visibility.PUBLIC,
    )


@pytest.fixture
def client():
    return APIClient()


def star_url(repository):
    return f"/api/{repository.owner.username}/{repository.name}/star/"


@pytest.mark.django_db
def test_user_can_star_repository(client, users, repository):
    client.force_authenticate(user=users["reader"])

    response = client.post(star_url(repository))

    assert response.status_code == 200
    assert response.data["starred"] is True
    assert response.data["stars_count"] == 1
    assert (
        Star.objects.filter(
            user=users["reader"],
            repository=repository,
        ).count()
        == 1
    )


@pytest.mark.django_db
def test_repeated_star_does_not_create_duplicate(client, users, repository):
    client.force_authenticate(user=users["reader"])

    client.post(star_url(repository))
    response = client.post(star_url(repository))

    assert response.status_code == 200
    assert response.data["stars_count"] == 1
    assert Star.objects.filter(repository=repository).count() == 1


@pytest.mark.django_db
def test_user_can_unstar_repository(client, users, repository):
    Star.objects.create(user=users["reader"], repository=repository)
    client.force_authenticate(user=users["reader"])

    response = client.delete(star_url(repository))

    assert response.status_code == 200
    assert response.data["starred"] is False
    assert response.data["stars_count"] == 0
    assert not Star.objects.filter(
        user=users["reader"],
        repository=repository,
    ).exists()


@pytest.mark.django_db
def test_user_can_check_star_status(client, users, repository):
    Star.objects.create(user=users["reader"], repository=repository)
    client.force_authenticate(user=users["reader"])

    response = client.get(star_url(repository))

    assert response.status_code == 200
    assert response.data["starred"] is True


@pytest.mark.django_db
def test_anonymous_user_cannot_star_repository(client, repository):
    response = client.post(star_url(repository))

    assert response.status_code == 401


@pytest.mark.django_db
def test_user_can_list_starred_repositories(client, users, repository):
    Star.objects.create(user=users["reader"], repository=repository)
    client.force_authenticate(user=users["reader"])

    response = client.get("/api/stars/")

    assert response.status_code == 200
    assert len(response.data) == 1
    assert response.data[0]["name"] == repository.name
    assert response.data[0]["stars_count"] == 1


@pytest.mark.django_db
def test_starred_list_contains_only_current_users_stars(client, users, repository):
    another_repository = Repository.objects.create(
        owner=users["reader"],
        name="AnotherRepo",
        visibility=Repository.Visibility.PUBLIC,
    )

    Star.objects.create(user=users["reader"], repository=repository)
    Star.objects.create(user=users["outsider"], repository=another_repository)

    client.force_authenticate(user=users["reader"])
    response = client.get("/api/stars/")

    assert response.status_code == 200
    assert [item["name"] for item in response.data] == [repository.name]


@pytest.mark.django_db
def test_user_cannot_star_private_repository_without_read_access(client, users):
    private_repository = Repository.objects.create(
        owner=users["owner"],
        name="PrivateRepo",
        visibility=Repository.Visibility.PRIVATE,
    )
    client.force_authenticate(user=users["outsider"])

    response = client.post(star_url(private_repository))

    assert response.status_code == 403
    assert not Star.objects.filter(repository=private_repository).exists()


@pytest.mark.django_db
def test_collaborator_can_star_private_repository(client, users):
    private_repository = Repository.objects.create(
        owner=users["owner"],
        name="PrivateRepo",
        visibility=Repository.Visibility.PRIVATE,
    )
    Collaborator.objects.create(
        user=users["reader"],
        repository=private_repository,
        role=CollaboratorRole.READ,
    )
    client.force_authenticate(user=users["reader"])

    response = client.post(star_url(private_repository))

    assert response.status_code == 200
    assert response.data["starred"] is True
