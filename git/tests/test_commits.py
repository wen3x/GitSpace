from pathlib import Path

import pygit2
import pytest
from rest_framework import status

from repositories.models import Repository


@pytest.fixture
def repository(user, settings, tmp_path):
    settings.REPOSITORIES_ROOT = tmp_path

    repo = Repository.objects.create(
        owner=user,
        name="test-repo",
        visibility="public",
        default_branch="main",
    )

    repo_path = (
        Path(settings.REPOSITORIES_ROOT) / str(repo.pk // 1000) / f"{repo.pk}.git"
    )
    repo_path.parent.mkdir(parents=True, exist_ok=True)

    git_repo = pygit2.init_repository(
        str(repo_path),
        bare=True,
        initial_head="main",
    )

    return repo, git_repo


def create_commit(git_repo, message, parent_ids=None, files=None):
    tree_builder = git_repo.TreeBuilder()

    for path, content in (files or {}).items():
        blob_id = git_repo.create_blob(content)
        tree_builder.insert(
            path,
            blob_id,
            pygit2.GIT_FILEMODE_BLOB,
        )

    tree_id = tree_builder.write()
    signature = pygit2.Signature("Test User", "test@example.com")

    return git_repo.create_commit(
        "HEAD",
        signature,
        signature,
        message,
        tree_id,
        parent_ids or [],
    )


@pytest.mark.django_db
def test_list_commits(api_client, repository):
    repo, git_repo = repository

    first = create_commit(git_repo, "First commit")
    second = create_commit(git_repo, "Second commit", [first])

    url = f"/api/repos/{repo.owner.username}/{repo.name}/commits/"
    response = api_client.get(url)

    assert response.status_code == status.HTTP_200_OK, response.data
    assert len(response.data["commits"]) == 2
    assert response.data["commits"][0]["sha"] == str(second)
    assert response.data["commits"][1]["sha"] == str(first)


@pytest.mark.django_db
def test_commit_detail(api_client, repository):
    repo, git_repo = repository

    commit_id = create_commit(git_repo, "Initial commit")

    url = f"/api/repos/{repo.owner.username}/{repo.name}/commits/{commit_id}/"
    response = api_client.get(url)

    assert response.status_code == status.HTTP_200_OK
    assert response.data["sha"] == str(commit_id)
    assert response.data["message"] == "Initial commit"
    assert response.data["author"]["name"] == "Test User"
    assert response.data["author"]["email"] == "test@example.com"
    assert response.data["parents"] == []


@pytest.mark.django_db
def test_commit_detail_includes_parents(api_client, repository):
    repo, git_repo = repository

    first = create_commit(git_repo, "First commit")
    second = create_commit(git_repo, "Second commit", [first])

    url = f"/api/repos/{repo.owner.username}/{repo.name}/commits/{second}/"
    response = api_client.get(url)

    assert response.status_code == status.HTTP_200_OK
    assert response.data["parents"] == [str(first)]


@pytest.mark.django_db
def test_list_commits_with_ref(api_client, repository):
    repo, git_repo = repository

    first = create_commit(git_repo, "First commit")
    create_commit(git_repo, "Second commit", [first])

    url = f"/api/repos/{repo.owner.username}/{repo.name}/commits/?ref=main"
    response = api_client.get(url)

    assert response.status_code == status.HTTP_200_OK
    assert len(response.data["commits"]) == 2


@pytest.mark.django_db
def test_list_commits_with_path(api_client, repository):
    repo, git_repo = repository

    first = create_commit(
        git_repo,
        "Add README",
        files={"README.md": b"first"},
    )
    create_commit(
        git_repo,
        "Add source",
        [first],
        {
            "README.md": b"first",
            "main.py": b"print('hello')",
        },
    )

    url = f"/api/repos/{repo.owner.username}/{repo.name}/commits/?path=README.md"
    response = api_client.get(url)

    assert response.status_code == status.HTTP_200_OK
    assert [item["message"] for item in response.data["commits"]] == ["Add README"]


@pytest.mark.django_db
def test_list_commits_with_cursor(api_client, repository):
    repo, git_repo = repository

    first = create_commit(git_repo, "First commit")
    second = create_commit(git_repo, "Second commit", [first])
    create_commit(git_repo, "Third commit", [second])

    url = (
        f"/api/repos/{repo.owner.username}/{repo.name}"
        f"/commits/?page={second}&per_page=1"
    )
    response = api_client.get(url)

    assert response.status_code == status.HTTP_200_OK
    assert len(response.data["commits"]) == 1
    assert response.data["commits"][0]["sha"] == str(first)


@pytest.mark.django_db
def test_missing_commit_returns_404(api_client, repository):
    repo, _ = repository

    url = f"/api/repos/{repo.owner.username}/{repo.name}/commits/{'0' * 40}/"
    response = api_client.get(url)

    assert response.status_code == status.HTTP_404_NOT_FOUND


@pytest.mark.django_db
def test_empty_repository_commits(api_client, repository):
    repo, _ = repository

    url = f"/api/repos/{repo.owner.username}/{repo.name}/commits/"
    response = api_client.get(url)

    assert response.status_code == status.HTTP_200_OK
    assert response.data["commits"] == []
    assert response.data["next_cursor"] is None
