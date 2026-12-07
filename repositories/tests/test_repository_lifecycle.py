import pygit2
import pytest
from django.db import transaction
from django.test import override_settings

from repositories.models import Repository
from repositories.services.lifecycle import create_repository
from repositories.services.storage import repo_path


@pytest.mark.django_db
class TestRepositoryLifecycle:
    def test_create_repository(
        self, user, tmp_path, django_capture_on_commit_callbacks
    ):
        with override_settings(REPOSITORIES_ROOT=tmp_path):
            with django_capture_on_commit_callbacks(execute=True):
                repo = create_repository(
                    owner=user,
                    name="GitSpace",
                )

            assert Repository.objects.filter(pk=repo.pk).exists()

            path = repo_path(repo)
            assert path.exists()

            git_repo = pygit2.Repository(str(path))
            assert git_repo.is_bare is True
            assert git_repo.head_is_unborn is True
            assert git_repo.lookup_reference("HEAD").target == "refs/heads/main"

    def test_create_repository_with_custom_branch(
        self, user, tmp_path, django_capture_on_commit_callbacks
    ):
        with override_settings(REPOSITORIES_ROOT=tmp_path):
            with django_capture_on_commit_callbacks(execute=True):
                repo = create_repository(
                    owner=user,
                    name="GitSpace",
                    default_branch="develop",
                )

            git_repo = pygit2.Repository(str(repo_path(repo)))

            assert git_repo.lookup_reference("HEAD").target == "refs/heads/develop"

    def test_create_repository_rolls_back_on_disk_error(
        self, user, tmp_path, monkeypatch, django_capture_on_commit_callbacks
    ):
        def fail_init(repo):
            raise OSError("Disk error")

        monkeypatch.setattr(
            "repositories.services.lifecycle.init_bare",
            fail_init,
        )

        with override_settings(REPOSITORIES_ROOT=tmp_path):
            with pytest.raises(OSError, match="Disk error"):
                with django_capture_on_commit_callbacks(execute=True):
                    create_repository(
                        owner=user,
                        name="GitSpace",
                    )

        assert not Repository.objects.filter(
            owner=user,
            name="GitSpace",
        ).exists()

    def test_create_repository_does_not_run_on_rollback(
        self, user, tmp_path, monkeypatch
    ):
        called = False

        def fake_init(repo):
            nonlocal called
            called = True

        monkeypatch.setattr(
            "repositories.services.lifecycle.init_bare",
            fake_init,
        )

        with override_settings(REPOSITORIES_ROOT=tmp_path):
            with pytest.raises(RuntimeError):
                with transaction.atomic():
                    create_repository(
                        owner=user,
                        name="GitSpace",
                    )
                    raise RuntimeError("Force rollback")

        assert called is False
        assert not Repository.objects.filter(
            owner=user,
            name="GitSpace",
        ).exists()
