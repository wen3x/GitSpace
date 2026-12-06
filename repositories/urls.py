from django.urls import path

from .views import (
    CreateRepository,
    RepositoryArchive,
    RepositoryCollaborators,
    RepositoryDelete,
    RepositoryDetail,
    RepositoryList,
    RepositoryStar,
    RepositoryTransfer,
    RepositoryUpdate,
    StarredRepositories,
)

urlpatterns = [
    path("new/", CreateRepository.as_view(), name="CreateRepo"),
    path("repos/", RepositoryList.as_view(), name="RepoList"),
    path("stars/", StarredRepositories.as_view(), name="starred-repositories"),
    path(
        "<str:username>/<str:repo_name>/", RepositoryDetail.as_view(), name="RepoDetail"
    ),
    path(
        "<str:username>/<str:repo_name>/edit/",
        RepositoryUpdate.as_view(),
        name="RepoUpdate",
    ),
    path(
        "<str:username>/<str:repo_name>/delete/",
        RepositoryDelete.as_view(),
        name="RepoDelete",
    ),
    path(
        "<str:username>/<str:repo_name>/collaborators/",
        RepositoryCollaborators.as_view(),
        name="RepositoryCollaborators",
    ),
    path(
        "<str:username>/<str:repo_name>/archive/",
        RepositoryArchive.as_view(),
        name="RepositoryArchive",
    ),
    path(
        "<str:username>/<str:repo_name>/transfer/",
        RepositoryTransfer.as_view(),
        name="RepositoryTransfer",
    ),
    path(
        "<str:username>/<str:repo_name>/star/",
        RepositoryStar.as_view(),
        name="repository-star",
    ),
]
