from io import StringIO

import pytest
from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import override_settings
from django.utils import timezone

from repositories.models import Repository
from repositories.services.storage import init_bare


@pytest.fixture
def storage_root(tmp_path):
    with override_settings(REPOSITORIES_ROOT=tmp_path):
        yield tmp_path


@pytest.mark.django_db
def test_check_repos_reports_consistent_storage(user, storage_root):
    repo = Repository.objects.create(owner=user, name="active-repo")
    init_bare(repo)

    output = StringIO()
    call_command("check_repos", stdout=output)

    assert "Repository storage is consistent." in output.getvalue()


@pytest.mark.django_db
def test_check_repos_reports_active_repository_without_directory(
    user,
    storage_root,
):
    Repository.objects.create(owner=user, name="missing-repo")

    output = StringIO()

    with pytest.raises(CommandError, match="inconsistencies found"):
        call_command("check_repos", stdout=output)

    assert "Active records without directories:" in output.getvalue()


@pytest.mark.django_db
def test_check_repos_reports_orphan_directory(user, storage_root):
    repo = Repository.objects.create(owner=user, name="orphan-repo")
    init_bare(repo)
    repo_id = repo.pk
    repo.delete()

    output = StringIO()

    with pytest.raises(CommandError, match="inconsistencies found"):
        call_command("check_repos", stdout=output)

    assert f"Directories without database records: [{repo_id}]" in output.getvalue()


@pytest.mark.django_db
def test_check_repos_allows_deleted_repository_without_directory(
    user,
    storage_root,
):
    Repository.objects.create(
        owner=user,
        name="deleted-repo",
        deleted_at=timezone.now(),
    )

    output = StringIO()
    call_command("check_repos", stdout=output)

    assert "Soft-deleted records without directories:" in output.getvalue()
    assert "Repository storage is consistent." in output.getvalue()
