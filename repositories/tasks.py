from celery import shared_task
from django.db import transaction
from django.utils.dateparse import parse_datetime

from repositories.models import Repository
from repositories.services.storage import delete_repo_dir


@shared_task(
    name="repositories.delete_repository_directory",
    ignore_result=True,
)
def delete_repository_directory(
    repository_id: int,
    deleted_at: str,
) -> bool:
    deletion_time = parse_datetime(deleted_at)

    if deletion_time is None:
        raise ValueError("Invalid deletion timestamp.")

    with transaction.atomic():
        try:
            repo = Repository.objects.select_for_update().get(pk=repository_id)
        except Repository.DoesNotExist:
            return False

        if repo.deleted_at != deletion_time:
            return False

        delete_repo_dir(repo)

    return True
