import shutil
from pathlib import Path

import pygit2
from django.conf import settings

from repositories.models import Repository


def repo_path(repo: Repository) -> Path:
    repo_id = repo.pk

    if type(repo_id) is not int or repo_id <= 0:
        raise ValueError("Repository must have a valid positive integer ID.")

    root = Path(settings.REPOSITORIES_ROOT).resolve()

    candidate = root / str(repo_id // 1000) / f"{repo_id}.git"

    if candidate.parent.is_symlink() or candidate.is_symlink():
        raise ValueError("Repository path must not contain symlinks.")

    resolved_path = candidate.resolve()

    if not resolved_path.is_relative_to(root):
        raise ValueError("Repository path is outside the storage root.")

    return resolved_path


def init_bare(repo: Repository) -> pygit2.Repository:
    path = repo_path(repo)

    if path.exists():
        raise FileExistsError(f"Repository directory already exists: {path}")

    path.parent.mkdir(parents=True, exist_ok=True)

    path.mkdir()

    try:
        return pygit2.init_repository(
            str(path),
            bare=True,
            initial_head=repo.default_branch,
            flags=pygit2.enums.RepositoryInitFlag.NO_REINIT,
        )
    except Exception:
        shutil.rmtree(path, ignore_errors=True)
        raise


def delete_repo_dir(repo: Repository) -> None:
    path = repo_path(repo)

    if not path.exists():
        return

    shutil.rmtree(path)
