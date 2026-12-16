import pygit2
import pytest
from django.core.cache import cache
from rest_framework import status

from git.services import get_languages
from repositories.models import Repository
from repositories.services.storage import repo_path


@pytest.fixture
def repository(db, user, tmp_path, settings):
    settings.REPOSITORIES_ROOT = tmp_path

    repo = Repository.objects.create(
        owner=user,
        name="languages-test",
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
def test_languages_endpoint_counts_bytes_recursively(api_client, repository):
    repo, git_repo = repository

    python_content = b"print('hello')"
    javascript_content = b"console.log('hello')"
    markdown_content = b"# Project"

    create_commit_with_files(
        git_repo,
        {
            "src/main.py": python_content,
            "src/utils/helper.py": python_content,
            "web/app.js": javascript_content,
            "README.md": markdown_content,
            "image.png": b"\x00\x01\x02",
        },
    )

    url = f"/api/repos/{repo.owner.username}/{repo.name}/languages/"
    response = api_client.get(url)

    assert response.status_code == status.HTTP_200_OK
    assert response.data == {
        "Python": len(python_content) * 2,
        "Markdown": len(markdown_content),
        "JavaScript": len(javascript_content),
    }


@pytest.mark.django_db
def test_languages_empty_repository_returns_empty_dict(api_client, repository):
    repo, _ = repository

    url = f"/api/repos/{repo.owner.username}/{repo.name}/languages/"
    response = api_client.get(url)

    assert response.status_code == status.HTTP_200_OK
    assert response.data == {}


@pytest.mark.django_db
def test_languages_are_cached_by_commit_sha(repository, monkeypatch):
    repo, git_repo = repository

    create_commit_with_files(
        git_repo,
        {"main.py": b"print('hello')"},
    )

    commit = git_repo.revparse_single("HEAD")
    cache_key = f"git:languages:{repo.pk}:{commit.id}"
    cache.delete(cache_key)

    import git.services as services

    original = services._calculate_language_stats
    calls = 0

    def counted_calculation(git_repository, git_commit):
        nonlocal calls
        calls += 1
        return original(git_repository, git_commit)

    monkeypatch.setattr(
        services,
        "_calculate_language_stats",
        counted_calculation,
    )

    first = get_languages(git_repo, repo.pk)
    second = get_languages(git_repo, repo.pk)

    assert first == second
    assert calls == 1


@pytest.mark.django_db
def test_readme_endpoint_prefers_readme_md(api_client, repository):
    repo, git_repo = repository

    create_commit_with_files(
        git_repo,
        {
            "README.md": b"# Markdown README\n",
            "README": b"Plain README\n",
            "readme.md": b"Lowercase README\n",
        },
    )

    url = f"/api/repos/{repo.owner.username}/{repo.name}/readme/"
    response = api_client.get(url)

    assert response.status_code == status.HTTP_200_OK
    assert response.content == b"# Markdown README\n"
    assert response["Content-Type"].startswith("text/plain")


@pytest.mark.django_db
@pytest.mark.parametrize(
    ("filename", "content"),
    [
        ("README", b"Plain README\n"),
        ("readme.md", b"Lowercase README\n"),
    ],
)
def test_readme_endpoint_fallback_names(
    api_client,
    repository,
    filename,
    content,
):
    repo, git_repo = repository

    create_commit_with_files(
        git_repo,
        {filename: content},
    )

    url = f"/api/repos/{repo.owner.username}/{repo.name}/readme/"
    response = api_client.get(url)

    assert response.status_code == status.HTTP_200_OK
    assert response.content == content


@pytest.mark.django_db
def test_readme_endpoint_returns_404_when_missing(api_client, repository):
    repo, git_repo = repository

    create_commit_with_files(
        git_repo,
        {"main.py": b"print('hello')"},
    )

    url = f"/api/repos/{repo.owner.username}/{repo.name}/readme/"
    response = api_client.get(url)

    assert response.status_code == status.HTTP_404_NOT_FOUND


@pytest.mark.django_db
def test_readme_endpoint_returns_404_for_empty_repository(
    api_client,
    repository,
):
    repo, _ = repository

    url = f"/api/repos/{repo.owner.username}/{repo.name}/readme/"
    response = api_client.get(url)

    assert response.status_code == status.HTTP_404_NOT_FOUND
