import pytest
from django.test import override_settings
from rest_framework import status

from repositories.models import Repository
from repositories.services import lifecycle
from repositories.services.lifecycle import create_repository
from repositories.services.storage import init_bare, repo_path

pytestmark = pytest.mark.django_db


@pytest.fixture
def repository_storage(tmp_path):
    with override_settings(REPOSITORIES_ROOT=tmp_path):
        yield tmp_path


class TestRepositoryCreation:
    def test_create_repository_creates_database_record(
        self,
        user,
        repository_storage,
    ):
        repo = create_repository(
            owner=user,
            name="test-repo",
        )

        assert Repository.objects.filter(pk=repo.pk).exists()
        assert repo.owner == user
        assert repo.name == "test-repo"
        assert repo.default_branch == "main"

    def test_create_repository_creates_bare_repository(
        self,
        user,
        repository_storage,
    ):
        repo = create_repository(
            owner=user,
            name="test-repo",
        )

        path = repo_path(repo)

        assert path.is_dir()
        assert (path / "HEAD").is_file()
        assert (path / "objects").is_dir()
        assert (path / "refs").is_dir()

    def test_create_repository_preserves_optional_fields(
        self,
        user,
        repository_storage,
    ):
        repo = create_repository(
            owner=user,
            name="test-repo",
            description="Test description",
            visibility=Repository.Visibility.PUBLIC,
            default_branch="develop",
            topics=["django", "git"],
        )

        assert repo.description == "Test description"
        assert repo.visibility == Repository.Visibility.PUBLIC
        assert repo.default_branch == "develop"
        assert repo.topics == ["django", "git"]

    def test_create_repository_rolls_back_database_on_init_failure(
        self,
        user,
        repository_storage,
        monkeypatch,
    ):
        def fail_init(repo):
            raise RuntimeError("Git initialization failed")

        monkeypatch.setattr(lifecycle, "init_bare", fail_init)

        with pytest.raises(
            RuntimeError,
            match="Git initialization failed",
        ):
            create_repository(
                owner=user,
                name="failed-repo",
            )

        assert not Repository.objects.filter(
            owner=user,
            name="failed-repo",
        ).exists()

    def test_create_repository_does_not_delete_existing_directory(
        self,
        user,
        repository_storage,
    ):
        repo = Repository.objects.create(
            owner=user,
            name="existing-repo",
        )

        path = repo_path(repo)
        path.mkdir(parents=True)
        sentinel = path / "important.txt"
        sentinel.write_text("Do not delete")

        with pytest.raises(FileExistsError):
            init_bare(repo)

        assert path.is_dir()
        assert sentinel.read_text() == "Do not delete"


class TestRepositoryCreationAPI:
    def test_authenticated_user_can_create_repository(
        self,
        auth_client,
        repository_storage,
    ):
        response = auth_client.post(
            "/api/new/",
            {
                "name": "api-repo",
                "description": "Created through API",
                "visibility": "public",
                "default_branch": "main",
                "topics": ["django", "git"],
            },
            format="json",
        )

        assert response.status_code == status.HTTP_201_CREATED

        repo = Repository.objects.get(name="api-repo")

        assert repo.owner.username == "testuser"
        assert repo.description == "Created through API"
        assert repo.visibility == Repository.Visibility.PUBLIC
        assert repo.topics == ["django", "git"]
        assert repo_path(repo).is_dir()

    def test_unauthenticated_user_cannot_create_repository(
        self,
        api_client,
        repository_storage,
    ):
        response = api_client.post(
            "/api/new/",
            {"name": "unauthorized-repo"},
            format="json",
        )

        assert response.status_code == status.HTTP_401_UNAUTHORIZED

        assert not Repository.objects.filter(
            name="unauthorized-repo",
        ).exists()

    def test_invalid_repository_data_does_not_create_record(
        self,
        auth_client,
        user,
        repository_storage,
    ):
        response = auth_client.post(
            "/api/new/",
            {
                "name": "invalid repo name!",
            },
            format="json",
        )

        assert response.status_code == status.HTTP_400_BAD_REQUEST

        assert not Repository.objects.filter(
            owner=user,
            name="invalid repo name!",
        ).exists()
