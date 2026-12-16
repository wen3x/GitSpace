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


def create_commit(git_repo, files, message="Test commit", parents=None):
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
        parents or [],
    )


@pytest.mark.django_db
def test_commit_diff_returns_added_file(api_client, repository):
    repo, git_repo = repository

    commit_id = create_commit(
        git_repo,
        {"README.md": b"line one\nline two\n"},
    )

    url = f"/api/repos/{repo.owner.username}/{repo.name}/commits/{commit_id}/diff/"
    response = api_client.get(url)

    assert response.status_code == status.HTTP_200_OK
    assert response.data["truncated"] is False
    assert len(response.data["files"]) == 1

    file_data = response.data["files"][0]
    assert file_data["status"] == "added"
    assert file_data["old_path"] is None
    assert file_data["new_path"] == "README.md"
    assert file_data["additions"] == 2
    assert file_data["deletions"] == 0
    assert file_data["binary"] is False
    assert file_data["hunks"]


@pytest.mark.django_db
def test_commit_diff_returns_modified_file(api_client, repository):
    repo, git_repo = repository

    first = create_commit(
        git_repo,
        {"README.md": b"old content\n"},
        "Initial commit",
    )
    second = create_commit(
        git_repo,
        {"README.md": b"new content\n"},
        "Update README",
        [first],
    )

    url = f"/api/repos/{repo.owner.username}/{repo.name}/commits/{second}/diff/"
    response = api_client.get(url)

    assert response.status_code == status.HTTP_200_OK

    file_data = response.data["files"][0]
    assert file_data["status"] == "modified"
    assert file_data["old_path"] == "README.md"
    assert file_data["new_path"] == "README.md"
    assert file_data["additions"] == 1
    assert file_data["deletions"] == 1


@pytest.mark.django_db
def test_compare_refs(api_client, repository):
    repo, git_repo = repository

    base = create_commit(
        git_repo,
        {"README.md": b"initial\n"},
        "Initial commit",
    )
    head = create_commit(
        git_repo,
        {
            "README.md": b"initial\n",
            "main.py": b"print('hello')\n",
        },
        "Add source",
        [base],
    )

    git_repo.create_reference("refs/heads/feature/test", str(head))

    url = f"/api/repos/{repo.owner.username}/{repo.name}/compare/{base}...feature/test/"
    response = api_client.get(url)

    assert response.status_code == status.HTTP_200_OK
    assert len(response.data["files"]) == 1
    assert response.data["files"][0]["new_path"] == "main.py"
    assert response.data["files"][0]["status"] == "added"


@pytest.mark.django_db
def test_compare_invalid_format_returns_400(api_client, repository):
    repo, _ = repository

    url = f"/api/repos/{repo.owner.username}/{repo.name}/compare/main/"
    response = api_client.get(url)

    assert response.status_code == status.HTTP_400_BAD_REQUEST


@pytest.mark.django_db
def test_compare_missing_ref_returns_404(api_client, repository):
    repo, git_repo = repository

    create_commit(git_repo, {"README.md": b"content\n"})

    url = f"/api/repos/{repo.owner.username}/{repo.name}/compare/main...missing/"
    response = api_client.get(url)

    assert response.status_code == status.HTTP_404_NOT_FOUND


@pytest.mark.django_db
def test_binary_file_has_no_hunks(api_client, repository):
    repo, git_repo = repository

    commit_id = create_commit(
        git_repo,
        {"image.bin": b"\x00\x01\x02binary"},
    )

    url = f"/api/repos/{repo.owner.username}/{repo.name}/commits/{commit_id}/diff/"
    response = api_client.get(url)

    assert response.status_code == status.HTTP_200_OK

    file_data = response.data["files"][0]
    assert file_data["binary"] is True
    assert file_data["hunks"] == []


@pytest.mark.django_db
def test_diff_file_limit_sets_truncated(api_client, repository):
    repo, git_repo = repository

    files = {f"file_{index}.txt": f"content {index}\n".encode() for index in range(101)}
    commit_id = create_commit(git_repo, files)

    url = f"/api/repos/{repo.owner.username}/{repo.name}/commits/{commit_id}/diff/"
    response = api_client.get(url)

    assert response.status_code == status.HTTP_200_OK
    assert len(response.data["files"]) == 100
    assert response.data["truncated"] is True


@pytest.mark.django_db
def test_diff_line_limit_sets_truncated(api_client, repository):
    repo, git_repo = repository

    content = "".join(f"line {index}\n" for index in range(5100))
    commit_id = create_commit(
        git_repo,
        {"large.txt": content.encode()},
    )

    url = f"/api/repos/{repo.owner.username}/{repo.name}/commits/{commit_id}/diff/"
    response = api_client.get(url)

    assert response.status_code == status.HTTP_200_OK
    assert response.data["truncated"] is True

    returned_lines = sum(
        len(hunk["lines"])
        for file_data in response.data["files"]
        for hunk in file_data["hunks"]
    )
    assert returned_lines <= 5000
