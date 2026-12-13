from django.urls import path

from .views import (
    BranchDetailView,
    BranchListView,
    TagListView,
)

urlpatterns = [
    path(
        "repos/<str:username>/<str:repo_name>/branches/",
        BranchListView.as_view(),
        name="git-branch-list",
    ),
    path(
        "repos/<str:username>/<str:repo_name>/branches/<path:ref>/",
        BranchDetailView.as_view(),
        name="git-branch-detail",
    ),
    path(
        "repos/<str:username>/<str:repo_name>/tags/",
        TagListView.as_view(),
        name="git-tag-list",
    ),
]
