from django.urls import path

from .views import (
    CreateRepository,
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
]
