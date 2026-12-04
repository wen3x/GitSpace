from django.urls import path

from .views import (
    CreateRepository,
    RepositoryDetail,
    RepositoryList,
    RepositoryUpdate,
)

urlpatterns = [
    path("create-repo/", CreateRepository.as_view(), name="CreateRepo"),
    path("repositories/", RepositoryList.as_view(), name="RepoList"),
    path(
        "<str:username>/<str:repo_name>/",
        RepositoryDetail.as_view(),
        name="repository-detail",
    ),
    path(
        "<str:username>/<str:repo_name>/edit/",
        RepositoryUpdate.as_view(),
        name="repository-update",
    ),
]
