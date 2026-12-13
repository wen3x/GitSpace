import pygit2
import pytest
from rest_framework.test import APIClient

from repositories.models import Repository


def create_commit(git_repo, message="Initial commit"):
    tree = git_repo.TreeBuilder().write()
    signature = pygit2.Signature("Test User", "test@example.com")

    return git_repo.create_commit(
        "HEAD",
        signature,
        signature,
        message,
        tree,
        [],
    )


@pytest.fixture
def api_client():
    return APIClient()


@pytest.fixture
def repository(db, user, tmp_path, settings):
    settings.REPOSITORIES_ROOT = tmp_path

    repo = Repository.objects.create(
        owner=user,
        name="test-repo",
        visibility="public",
        default_branch="main",
    )

    from repositories.services.storage import repo_path

    path = repo_path(repo)
    path.parent.mkdir(parents=True, exist_ok=True)

    git_repo = pygit2.init_repository(
        str(path),
        bare=True,
        initial_head="main",
    )

    return repo, git_repo


@pytest.mark.django_db
def test_branch_list_endpoint(api_client, repository):
    repo, git_repo = repository
    create_commit(git_repo)

    response = api_client.get(f"/api/repos/{repo.owner.username}/{repo.name}/branches/")

    assert response.status_code == 200
    assert isinstance(response.data, list)
    assert len(response.data) == 1
    assert response.data[0]["name"] == "main"
    assert response.data[0]["commit"]["sha"]


@pytest.mark.django_db
def test_branch_detail_endpoint(api_client, repository):
    repo, git_repo = repository
    create_commit(git_repo)

    response = api_client.get(
        f"/api/repos/{repo.owner.username}/{repo.name}/branches/main/"
    )

    assert response.status_code == 200
    assert response.data["name"] == "main"
    assert response.data["commit"]["message"] == "Initial commit"


@pytest.mark.django_db
def test_nested_branch_endpoint(api_client, repository):
    repo, git_repo = repository

    commit_id = create_commit(git_repo)
    git_repo.create_reference("refs/heads/feature/login", commit_id)

    response = api_client.get(
        f"/api/repos/{repo.owner.username}/{repo.name}/branches/feature/login/"
    )

    assert response.status_code == 200
    assert response.data["name"] == "feature/login"


@pytest.mark.django_db
def test_tag_list_endpoint(api_client, repository):
    repo, git_repo = repository

    commit_id = create_commit(git_repo)
    git_repo.create_reference("refs/tags/v1.0.0", commit_id)

    response = api_client.get(f"/api/repos/{repo.owner.username}/{repo.name}/tags/")

    assert response.status_code == 200
    assert len(response.data) == 1
    assert response.data[0]["name"] == "v1.0.0"


@pytest.mark.django_db
def test_empty_repository_endpoints(api_client, repository):
    repo, _ = repository
    base_url = f"/api/repos/{repo.owner.username}/{repo.name}"

    branches_response = api_client.get(f"{base_url}/branches/")
    tags_response = api_client.get(f"{base_url}/tags/")

    assert branches_response.status_code == 200
    assert branches_response.data == []

    assert tags_response.status_code == 200
    assert tags_response.data == []


@pytest.mark.django_db
def test_missing_branch_returns_404(api_client, repository):
    repo, _ = repository

    response = api_client.get(
        f"/api/repos/{repo.owner.username}/{repo.name}/branches/missing/"
    )

    assert response.status_code == 404


@pytest.mark.django_db
def test_private_repository_is_not_accessible_anonymously(api_client, repository):
    repo, _ = repository
    repo.visibility = "private"
    repo.save(update_fields=["visibility"])

    response = api_client.get(f"/api/repos/{repo.owner.username}/{repo.name}/branches/")

    assert response.status_code == 404
