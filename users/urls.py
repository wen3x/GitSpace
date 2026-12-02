from django.urls import include, path

from .views import (
    ChangeEmailView,
    ChangePasswordView,
    ConfirmEmailChangeView,
    LoginView,
    LogoutView,
    PersonalAccessTokenListCreateView,
    PersonalAccessTokenRevokeView,
    RefreshView,
    RegisterView,
    ResendVerificationView,
    VerifyEmailView,
)

urlpatterns = [
    # Authentication
    path("register/", RegisterView.as_view(), name="register"),
    path("verify-email/", VerifyEmailView.as_view(), name="verify-email"),
    path(
        "resend-verification/",
        ResendVerificationView.as_view(),
        name="resend-verification",
    ),
    path("login/", LoginView.as_view(), name="login"),
    path("refresh/", RefreshView.as_view(), name="refresh"),
    path("logout/", LogoutView.as_view(), name="logout"),
    path(
        "change-password/",
        ChangePasswordView.as_view(),
        name="change-password",
    ),
    path(
        "change-email/",
        ChangeEmailView.as_view(),
        name="change-email",
    ),
    path(
        "confirm-email-change/",
        ConfirmEmailChangeView.as_view(),
        name="confirm-email-change",
    ),
    # Personal Tokens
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
    # Profiles
    path("", include("users.api_urls")),
]
