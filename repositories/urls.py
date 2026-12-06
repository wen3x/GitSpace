from django.urls import path

from .views import (
    CreateRepository,
    RepositoryCollaborators,
    RepositoryDelete,
    RepositoryDetail,
    RepositoryList,
    RepositoryUpdate,
)

urlpatterns = [
    path("new/", CreateRepository.as_view(), name="CreateRepo"),
    path("repos/", RepositoryList.as_view(), name="RepoList"),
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
]
