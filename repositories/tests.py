import pytest
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction

from repositories.models import Repository


@pytest.mark.django_db
class TestRepository:
    def test_create_repository(self, user):
        repository = Repository.objects.create(
            owner=user,
            name="GitSpace",
        )

        assert repository.name == "GitSpace"
        assert repository.visibility == Repository.Visibility.PRIVATE
        assert repository.default_branch == "main"
        assert repository.is_archived is False
        assert repository.deleted_at is None

    @pytest.mark.parametrize(
        "name",
        [
            ".",
            "..",
            "repository.git",
            "repository.GIT",
            "repository name",
            "repository@name",
        ],
    )
    def test_invalid_repository_name(self, user, name):
        repository = Repository(
            owner=user,
            name=name,
        )

        with pytest.raises(ValidationError):
            repository.full_clean()

    @pytest.mark.parametrize(
        "name",
        [
            "repository",
            "repository-name",
            "repository_name",
            "repository.name",
            "Repository123",
        ],
    )
    def test_valid_repository_name(self, user, name):
        repository = Repository(
            owner=user,
            name=name,
        )

        repository.full_clean()

    def test_repository_name_is_case_insensitive(self, user):
        Repository.objects.create(
            owner=user,
            name="GitSpace",
        )

        with pytest.raises(IntegrityError):
            with transaction.atomic():
                Repository.objects.create(
                    owner=user,
                    name="gitspace",
                )

    def test_deleted_repository_name_can_be_reused(self, user):
        Repository.objects.create(
            owner=user,
            name="GitSpace",
            deleted_at=__import__("django.utils.timezone", fromlist=["now"]).now(),
        )

        repository = Repository.objects.create(
            owner=user,
            name="gitspace",
        )

        assert repository.pk is not None
