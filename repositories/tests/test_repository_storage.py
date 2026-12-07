import pygit2
import pytest
from django.test import override_settings

from repositories.models import Repository
from repositories.services.storage import (
    delete_repo_dir,
    init_bare,
    repo_path,
)


@pytest.fixture
def repository(user):
    return Repository.objects.create(
        owner=user,
        name="GitSpace",
    )


@pytest.mark.django_db
class TestRepositoryStorage:
    def test_repo_path(self, repository, tmp_path):
        with override_settings(REPOSITORIES_ROOT=tmp_path):
            path = repo_path(repository)

        assert path == tmp_path / "0" / f"{repository.pk}.git"

    def test_repo_path_ignores_repository_name(self, repository, tmp_path):
        repository.name = "../../etc/passwd"

        with override_settings(REPOSITORIES_ROOT=tmp_path):
            path = repo_path(repository)

        assert path == tmp_path / "0" / f"{repository.pk}.git"

    def test_repo_path_rejects_unsaved_repository(self, user):
        repository = Repository(
            owner=user,
            name="GitSpace",
        )

        with pytest.raises(ValueError):
            repo_path(repository)

    def test_repo_path_rejects_symlink(self, repository, tmp_path):
        outside = tmp_path / "outside"
        outside.mkdir()

        shard = tmp_path / str(repository.pk // 1000)
        shard.symlink_to(outside, target_is_directory=True)

        with override_settings(REPOSITORIES_ROOT=tmp_path):
            with pytest.raises(ValueError):
                repo_path(repository)

    def test_init_bare(self, repository, tmp_path):
        with override_settings(REPOSITORIES_ROOT=tmp_path):
            git_repo = init_bare(repository)

        assert isinstance(git_repo, pygit2.Repository)
        assert git_repo.is_bare is True
        assert git_repo.head_is_unborn is True
        assert git_repo.lookup_reference("HEAD").target == "refs/heads/main"

    def test_init_bare_uses_custom_default_branch(self, repository, tmp_path):
        repository.default_branch = "develop"

        with override_settings(REPOSITORIES_ROOT=tmp_path):
            git_repo = init_bare(repository)

        assert git_repo.lookup_reference("HEAD").target == "refs/heads/develop"

    def test_init_bare_rejects_existing_repository(self, repository, tmp_path):
        with override_settings(REPOSITORIES_ROOT=tmp_path):
            init_bare(repository)

            with pytest.raises(FileExistsError):
                init_bare(repository)

    def test_delete_repo_dir(self, repository, tmp_path):
        with override_settings(REPOSITORIES_ROOT=tmp_path):
            path = repo_path(repository)

            init_bare(repository)
            assert path.exists()

            delete_repo_dir(repository)

            assert not path.exists()

    def test_delete_nonexistent_repo(self, repository, tmp_path):
        with override_settings(REPOSITORIES_ROOT=tmp_path):
            delete_repo_dir(repository)
