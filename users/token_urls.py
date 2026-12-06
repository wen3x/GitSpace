from django.urls import path

from .views import (
    PersonalAccessTokenListCreateView,
    PersonalAccessTokenRevokeView,
)

urlpatterns = [
    path(
        "tokens/",
        PersonalAccessTokenListCreateView.as_view(),
        name="personal-token-list-create",
    ),
    path(
        "tokens/<int:pk>/",
        PersonalAccessTokenRevokeView.as_view(),
        name="personal-token-revoke",
    ),
]
