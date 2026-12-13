import pygit2 as pygit
import pytest
from django.test import override_settings

from repositories.git_api.services import (
    branch_exists,
    list_branches,
    list_tags,
)
from repositories.models import Repository
from repositories.serializers import RepositorySerializer
from repositories.services.storage import init_bare


def create_commit(git_repo, branch_name="main", message="Initial commit"):
    signature = pygit.Signature("wen3x", "wen3x@test.com")
    tree = git_repo.TreeBuilder().write()

    commit_id = git_repo.create_commit(
        f"refs/heads/{branch_name}",
        signature,
        signature,
        message,
        tree,
        [],
    )

    return commit_id


@pytest.mark.django_db
class TestGitBranchesAndTags:
    def setup_repository(self, user, tmp_path):
        repository = Repository.objects.create(
            owner=user,
            name="GitSpace",
        )
        git_repo = init_bare(repository)
        return repository, git_repo

    def test_empty_repository_returns_empty_lists(self, user, tmp_path):
        with override_settings(REPOSITORIES_ROOT=tmp_path):
            _, git_repo = self.setup_repository(user, tmp_path)

            assert git_repo.head_is_unborn
            assert list_branches(git_repo) == []
            assert list_tags(git_repo) == []

    def test_lists_branches_with_latest_commit(self, user, tmp_path):
        with override_settings(REPOSITORIES_ROOT=tmp_path):
            _, git_repo = self.setup_repository(user, tmp_path)

            commit_id = create_commit(git_repo, "main")

            branches = list_branches(git_repo)

            assert len(branches) == 1
            assert branches[0]["name"] == "main"
            assert branches[0]["commit"]["sha"] == str(commit_id)
            assert branches[0]["commit"]["message"] == "Initial commit"

    def test_supports_nested_branch_names(self, user, tmp_path):
        with override_settings(REPOSITORIES_ROOT=tmp_path):
            _, git_repo = self.setup_repository(user, tmp_path)

            commit_id = create_commit(git_repo, "feature/login")

            branches = list_branches(git_repo)

            assert len(branches) == 1
            assert branches[0]["name"] == "feature/login"
            assert branches[0]["commit"]["sha"] == str(commit_id)

    def test_lists_tags(self, user, tmp_path):
        with override_settings(REPOSITORIES_ROOT=tmp_path):
            _, git_repo = self.setup_repository(user, tmp_path)

            commit_id = create_commit(git_repo)
            git_repo.create_reference("refs/tags/v1.0.0", commit_id)

            tags = list_tags(git_repo)

            assert len(tags) == 1
            assert tags[0]["name"] == "v1.0.0"
            assert tags[0]["commit"]["sha"] == str(commit_id)

    def test_branch_exists(self, user, tmp_path):
        with override_settings(REPOSITORIES_ROOT=tmp_path):
            repository, git_repo = self.setup_repository(user, tmp_path)

            assert not branch_exists(repository, "main")

            create_commit(git_repo, "main")

            assert branch_exists(repository, "main")
            assert not branch_exists(repository, "missing")

    def test_default_branch_must_exist_when_changed(self, user, tmp_path):
        with override_settings(REPOSITORIES_ROOT=tmp_path):
            repository, git_repo = self.setup_repository(user, tmp_path)
            create_commit(git_repo, "develop")

            serializer = RepositorySerializer(
                repository,
                data={"default_branch": "missing"},
                partial=True,
            )

            assert not serializer.is_valid()
            assert "default_branch" in serializer.errors

            serializer = RepositorySerializer(
                repository,
                data={"default_branch": "develop"},
                partial=True,
            )

            assert serializer.is_valid(), serializer.errors
