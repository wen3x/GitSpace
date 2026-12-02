from django.contrib.auth import get_user_model
from rest_framework_simplejwt.tokens import RefreshToken

User = get_user_model()


def make_user(**kwargs):
    defaults = {
        "username": "user",
        "email": "user@example.com",
        "password": "Marsel=mon-chat",
        "is_active": True,
        "is_email_verified": True,
    }
    defaults.update(kwargs)
    password = defaults.pop("password")
    return User.objects.create_user(password=password, **defaults)


def jwt_for(user):
    refresh = RefreshToken.for_user(user)
    return str(refresh.access_token), str(refresh)
