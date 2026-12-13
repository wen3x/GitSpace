import pygit2 as pygit
from django.http import Http404

from repositories.models import Repository
from repositories.permissions import can_read
from repositories.services.storage import repo_path


def get_git_repository(repository: Repository) -> pygit.Repository:
    # Open the repository's bare Git storage.
    try:
        path = repo_path(repository)

        if not path.is_dir():
            raise Http404("Git repository storage was not found.")

        git_repo = pygit.Repository(str(path))

        if not git_repo.is_bare:
            raise Http404("Repository storage is not a bare Git repository.")

        return git_repo

    except Http404:
        raise
    except (ValueError, pygit.GitError, OSError) as exc:
        raise Http404("Git repository storage is unavailable.") from exc


def get_accessible_repository(user, username: str, repo_name: str) -> Repository:
    # Resolve a repository and enforce its read permissions.
    from django.shortcuts import get_object_or_404

    repository = get_object_or_404(
        Repository.objects.select_related("owner"),
        owner__username__iexact=username,
        name__iexact=repo_name,
        deleted_at__isnull=True,
    )

    if not can_read(user, repository):
        raise Http404("Repository not found.")

    return repository


def get_branch(git_repo: pygit.Repository, branch_name: str):
    # Return a local branch reference or None.
    if not branch_name or "\x00" in branch_name:
        return None

    reference_name = f"refs/heads/{branch_name}"

    try:
        return git_repo.lookup_reference(reference_name)
    except (KeyError, pygit.GitError):
        return None


def get_reference_commit(git_repo: pygit.Repository, reference):
    # Peel a reference to a commit. Return None for unborn/non-commit refs.
    try:
        return reference.peel(pygit.Commit)
    except (KeyError, ValueError, TypeError, pygit.GitError):
        return None


def serialize_commit(commit: pygit.Commit) -> dict:
    author = commit.author

    return {
        "sha": str(commit.id),
        "message": commit.message,
        "author": {
            "name": author.name,
            "email": author.email,
            "date": author.time,
        },
    }


def serialize_branch(git_repo: pygit.Repository, reference) -> dict:
    commit = get_reference_commit(git_repo, reference)

    return {
        "name": reference.shorthand.removeprefix("refs/heads/"),
        "commit": serialize_commit(commit) if commit else None,
        "protected": False,
    }


def serialize_tag(git_repo: pygit.Repository, reference) -> dict:
    commit = get_reference_commit(git_repo, reference)

    return {
        "name": reference.shorthand.removeprefix("refs/tags/"),
        "commit": serialize_commit(commit) if commit else None,
    }


def list_branches(git_repo: pygit.Repository) -> list[dict]:
    branches = []

    for reference_name in git_repo.raw_listall_references():
        name = reference_name.decode("utf-8", errors="replace")

        if not name.startswith("refs/heads/"):
            continue

        try:
            reference = git_repo.lookup_reference(name)
        except (KeyError, pygit.GitError):
            continue

        branches.append(serialize_branch(git_repo, reference))

    return sorted(branches, key=lambda item: item["name"])


def list_tags(git_repo: pygit.Repository) -> list[dict]:
    tags = []

    for reference_name in git_repo.raw_listall_references():
        name = reference_name.decode("utf-8", errors="replace")

        if not name.startswith("refs/tags/"):
            continue

        try:
            reference = git_repo.lookup_reference(name)
        except (KeyError, pygit.GitError):
            continue

        tags.append(serialize_tag(git_repo, reference))

    return sorted(tags, key=lambda item: item["name"])


def branch_exists(repository: Repository, branch_name: str) -> bool:
    # Check that a local branch exists in the repository storage.
    if not branch_name or "\x00" in branch_name:
        return False

    try:
        git_repo = get_git_repository(repository)
    except Http404:
        return False

    return get_branch(git_repo, branch_name) is not None
