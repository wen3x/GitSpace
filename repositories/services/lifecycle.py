import logging

from django.conf import settings
from django.db import transaction
from django.utils import timezone

from repositories.models import Repository
from repositories.services.storage import init_bare, repo_path
from repositories.tasks import delete_repository_directory

logger = logging.getLogger(__name__)


def create_repository(
    *,
    owner,
    name: str,
    default_branch: str = "main",
    description: str = "",
    visibility: str = Repository.Visibility.PRIVATE,
    topics: list[str] | None = None,
) -> Repository:
    with transaction.atomic():
        repo = Repository.objects.create(
            owner=owner,
            name=name,
            default_branch=default_branch,
            description=description,
            visibility=visibility,
            topics=topics or [],
        )

        init_bare(repo)

    return repo


def soft_delete_repository(repo: Repository) -> Repository:
    with transaction.atomic():
        locked_repo = Repository.objects.select_for_update().get(pk=repo.pk)

        if locked_repo.deleted_at is not None:
            return locked_repo

        locked_repo.deleted_at = timezone.now()
        locked_repo.save(update_fields=["deleted_at"])

        deletion_timestamp = locked_repo.deleted_at.isoformat()

        transaction.on_commit(
            lambda: delete_repository_directory.apply_async(
                args=[locked_repo.pk, deletion_timestamp],
                countdown=settings.REPOSITORY_DELETE_DELAY_SECONDS,
            )
        )

    return locked_repo


def restore_repository(repo: Repository) -> Repository:
    with transaction.atomic():
        locked_repo = Repository.objects.select_for_update().get(pk=repo.pk)

        if locked_repo.deleted_at is None:
            return locked_repo

        if not repo_path(locked_repo).is_dir():
            raise ValueError("Repository directory has already been deleted.")

        locked_repo.deleted_at = None
        locked_repo.save(update_fields=["deleted_at"])

    return locked_repo
