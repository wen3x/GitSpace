from django.urls import path

from .views import (
    BranchDetailView,
    BranchListView,
    ContentsView,
    RawFileView,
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
    path(
        "repos/<str:username>/<str:repo_name>/contents/",
        ContentsView.as_view(),
        name="git-contents-root",
    ),
    path(
        "repos/<str:username>/<str:repo_name>/contents/<path:path>/",
        ContentsView.as_view(),
        name="git-contents",
    ),
    path(
        "repos/<str:username>/<str:repo_name>/raw/<path:path>/",
        RawFileView.as_view(),
        name="git-raw-file",
    ),
    path(
        "repos/<str:username>/<str:repo_name>/contents/",
        ContentsView.as_view(),
        name="git-contents-root",
    ),
    path(
        "repos/<str:username>/<str:repo_name>/contents/<path:path>",
        ContentsView.as_view(),
        name="git-contents",
    ),
    path(
        "repos/<str:username>/<str:repo_name>/raw/<path:path>/",
        RawFileView.as_view(),
        name="git-raw-file",
    ),
]
