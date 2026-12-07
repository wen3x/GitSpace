import pytest
from django.test import override_settings
from django.utils import timezone

from repositories.models import Repository
from repositories.services.lifecycle import (
    restore_repository,
    soft_delete_repository,
)
from repositories.services.storage import init_bare, repo_path
from repositories.tasks import delete_repository_directory


@pytest.fixture
def stored_repository(user, tmp_path):
    with override_settings(REPOSITORIES_ROOT=tmp_path):
        repo = Repository.objects.create(
            owner=user,
            name="test-repo",
        )
        init_bare(repo)

        yield repo


@pytest.mark.django_db
class TestRepositoryDeletion:
    def test_soft_delete_repository(
        self,
        stored_repository,
        monkeypatch,
        django_capture_on_commit_callbacks,
    ):
        scheduled = {}

        def fake_apply_async(*, args, countdown):
            scheduled["args"] = args
            scheduled["countdown"] = countdown

        monkeypatch.setattr(
            delete_repository_directory,
            "apply_async",
            fake_apply_async,
        )

        with override_settings(REPOSITORY_DELETE_DELAY_SECONDS=600):
            with django_capture_on_commit_callbacks(execute=True):
                repo = soft_delete_repository(stored_repository)

        assert repo.deleted_at is not None
        assert scheduled["args"][0] == repo.pk
        assert scheduled["args"][1] == repo.deleted_at.isoformat()
        assert scheduled["countdown"] == 600

    def test_soft_delete_does_not_schedule_twice(
        self,
        stored_repository,
        monkeypatch,
        django_capture_on_commit_callbacks,
    ):
        calls = []

        monkeypatch.setattr(
            delete_repository_directory,
            "apply_async",
            lambda **kwargs: calls.append(kwargs),
        )

        with django_capture_on_commit_callbacks(execute=True):
            first = soft_delete_repository(stored_repository)
            second = soft_delete_repository(stored_repository)

        assert first.deleted_at == second.deleted_at
        assert len(calls) == 1

    def test_delete_task_removes_directory(
        self,
        stored_repository,
    ):
        repo = soft_delete_repository(stored_repository)
        path = repo_path(repo)

        result = delete_repository_directory.run(
            repo.pk,
            repo.deleted_at.isoformat(),
        )

        assert result is True
        assert not path.exists()

        repo.refresh_from_db()
        assert repo.deleted_at is not None

    def test_delete_task_skips_restored_repository(
        self,
        stored_repository,
    ):
        repo = soft_delete_repository(stored_repository)
        path = repo_path(repo)
        deletion_timestamp = repo.deleted_at.isoformat()

        restore_repository(repo)

        result = delete_repository_directory.run(
            repo.pk,
            deletion_timestamp,
        )

        assert result is False
        assert path.exists()

        repo.refresh_from_db()
        assert repo.deleted_at is None

    def test_delete_task_skips_outdated_timestamp(
        self,
        stored_repository,
    ):
        repo = soft_delete_repository(stored_repository)
        path = repo_path(repo)

        old_timestamp = repo.deleted_at.isoformat()

        repo.deleted_at = timezone.now()
        repo.save(update_fields=["deleted_at"])

        result = delete_repository_directory.run(
            repo.pk,
            old_timestamp,
        )

        assert result is False
        assert path.exists()

    def test_restore_repository(
        self,
        stored_repository,
    ):
        repo = soft_delete_repository(stored_repository)

        restored = restore_repository(repo)

        assert restored.deleted_at is None
        assert repo_path(restored).exists()

    def test_restore_fails_after_directory_deletion(
        self,
        stored_repository,
    ):
        repo = soft_delete_repository(stored_repository)

        delete_repository_directory.run(
            repo.pk,
            repo.deleted_at.isoformat(),
        )

        with pytest.raises(
            ValueError,
            match="Repository directory has already been deleted",
        ):
            restore_repository(repo)
