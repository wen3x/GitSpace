from django.urls import path

from .views import MyProfileView, PublicUserProfileView

urlpatterns = [
    path("me/", MyProfileView.as_view(), name="my-profile"),
    path(
        "<str:username>/",
        PublicUserProfileView.as_view(),
        name="public-user-profile",
    ),
]
