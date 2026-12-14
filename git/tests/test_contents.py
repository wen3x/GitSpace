import pygit2
import pytest
from rest_framework import status

from repositories.models import Repository
from repositories.services.storage import repo_path


@pytest.fixture
def repository(db, user, tmp_path, settings):
    settings.REPOSITORIES_ROOT = tmp_path

    repo = Repository.objects.create(
        owner=user,
        name="test-repo",
        visibility="public",
        default_branch="main",
    )

    path = repo_path(repo)
    path.parent.mkdir(parents=True, exist_ok=True)

    git_repo = pygit2.init_repository(
        str(path),
        bare=True,
        initial_head="main",
    )

    return repo, git_repo


def create_commit_with_files(git_repo, files, message="Initial commit"):
    def build_tree(items):
        builder = git_repo.TreeBuilder()
        directories = {}

        for path, content in items.items():
            if "/" in path:
                dirname, rest = path.split("/", 1)
                directories.setdefault(dirname, {})[rest] = content
            else:
                blob_id = git_repo.create_blob(content)
                builder.insert(
                    path,
                    blob_id,
                    pygit2.GIT_FILEMODE_BLOB,
                )

        for dirname, children in directories.items():
            tree_id = build_tree(children)
            builder.insert(
                dirname,
                tree_id,
                pygit2.GIT_FILEMODE_TREE,
            )

        return builder.write()

    tree_id = build_tree(files)
    signature = pygit2.Signature("Test User", "test@example.com")

    return git_repo.create_commit(
        "HEAD",
        signature,
        signature,
        message,
        tree_id,
        [],
    )


@pytest.mark.django_db
def test_list_root_contents(api_client, repository):
    repo, git_repo = repository

    create_commit_with_files(
        git_repo,
        {
            "README.md": b"# Test",
            "main.py": b"print('hello')",
        },
    )

    url = f"/api/repos/{repo.owner.username}/{repo.name}/contents/"
    response = api_client.get(url)

    assert response.status_code == status.HTTP_200_OK
    assert len(response.data["entries"]) == 2

    names = {item["name"] for item in response.data["entries"]}
    assert names == {"README.md", "main.py"}


@pytest.mark.django_db
def test_list_nested_directory(api_client, repository):
    repo, git_repo = repository

    create_commit_with_files(
        git_repo,
        {
            "src/main.py": b"print('hello')",
            "src/utils/helper.py": b"def helper(): pass",
        },
    )

    url = f"/api/repos/{repo.owner.username}/{repo.name}/contents/src/"
    response = api_client.get(url)

    assert response.status_code == status.HTTP_200_OK

    names = {item["name"] for item in response.data["entries"]}
    assert names == {"main.py", "utils"}


@pytest.mark.django_db
def test_get_file_contents(api_client, repository):
    repo, git_repo = repository

    create_commit_with_files(
        git_repo,
        {
            "README.md": b"# Hello GitSpace",
        },
    )

    url = f"/api/repos/{repo.owner.username}/{repo.name}/contents/README.md"
    response = api_client.get(url)

    assert response.status_code == status.HTTP_200_OK
    assert response.data["name"] == "README.md"
    assert response.data["content"] == "# Hello GitSpace"
    assert response.data["encoding"] == "utf-8"


@pytest.mark.django_db
def test_get_contents_from_branch_ref(api_client, repository):
    repo, git_repo = repository

    create_commit_with_files(
        git_repo,
        {
            "README.md": b"branch content",
        },
    )

    url = f"/api/repos/{repo.owner.username}/{repo.name}/contents/README.md?ref=main"
    response = api_client.get(url)

    assert response.status_code == status.HTTP_200_OK
    assert response.data["content"] == "branch content"


@pytest.mark.django_db
def test_large_file_returns_metadata(api_client, repository):
    repo, git_repo = repository

    create_commit_with_files(
        git_repo,
        {
            "large.txt": b"a" * (1024 * 1024 + 1),
        },
    )

    url = f"/api/repos/{repo.owner.username}/{repo.name}/contents/large.txt"
    response = api_client.get(url)

    assert response.status_code == status.HTTP_200_OK
    assert response.data["truncated"] is True
    assert "content" not in response.data


@pytest.mark.django_db
def test_binary_file_returns_metadata(api_client, repository):
    repo, git_repo = repository

    create_commit_with_files(
        git_repo,
        {
            "image.bin": b"\x00\x01\x02binary",
        },
    )

    url = f"/api/repos/{repo.owner.username}/{repo.name}/contents/image.bin"
    response = api_client.get(url)

    assert response.status_code == status.HTTP_200_OK
    assert response.data["encoding"] is None
    assert "content" not in response.data


@pytest.mark.django_db
def test_raw_file_endpoint(api_client, repository):
    repo, git_repo = repository

    create_commit_with_files(
        git_repo,
        {
            "file.txt": b"raw file content",
        },
    )

    url = f"/api/repos/{repo.owner.username}/{repo.name}/raw/file.txt/"
    response = api_client.get(url)

    assert response.status_code == status.HTTP_200_OK
    assert response.content == b"raw file content"
    assert "Content-Disposition" in response


@pytest.mark.django_db
def test_missing_path_returns_404(api_client, repository):
    repo, git_repo = repository

    create_commit_with_files(
        git_repo,
        {
            "README.md": b"test",
        },
    )

    url = f"/api/repos/{repo.owner.username}/{repo.name}/contents/missing.txt"
    response = api_client.get(url)

    assert response.status_code == status.HTTP_404_NOT_FOUND


@pytest.mark.django_db
def test_invalid_path_returns_404(api_client, repository):
    repo, git_repo = repository

    create_commit_with_files(
        git_repo,
        {
            "README.md": b"test",
        },
    )

    url = f"/api/repos/{repo.owner.username}/{repo.name}/contents/../secret.txt"
    response = api_client.get(url)

    assert response.status_code == status.HTTP_404_NOT_FOUND


@pytest.mark.django_db
def test_empty_repository_contents(api_client, repository):
    repo, git_repo = repository

    url = f"/api/repos/{repo.owner.username}/{repo.name}/contents/"
    response = api_client.get(url)

    assert response.data["type"] == "dir"
    assert response.data["path"] == ""
    assert response.data["entries"] == []
