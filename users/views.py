from django.contrib.auth import get_user_model
from django.contrib.auth import login as django_login
from django.db import IntegrityError, transaction
from django.shortcuts import get_object_or_404
from rest_framework import status
from rest_framework.generics import (
    GenericAPIView,
    RetrieveAPIView,
    RetrieveUpdateAPIView,
)
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework_simplejwt.views import TokenObtainPairView, TokenRefreshView

from .serializers import (
    RegisterSerializer,
    ResendVerificationSerializer,
    UserProfileSerializer,
    UserProfileUpdateSerializer,
    VerifyEmailSerializer,
)
from .tasks import send_verification_email
from .throttles import (
    LoginRateThrottle,
    LogoutRateThrottle,
    RefreshRateThrottle,
)
from .tokens import verify_verification_token

User = get_user_model()


class LoginView(TokenObtainPairView):
    permission_classes = [AllowAny]
    authentication_classes = []
    throttle_classes = [LoginRateThrottle]

    def post(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        django_login(request._request, serializer.user)
        return Response(
            serializer.validated_data,
            status=status.HTTP_200_OK,
        )


class RefreshView(TokenRefreshView):
    throttle_classes = [RefreshRateThrottle]


class LogoutView(APIView):
    permission_classes = [AllowAny]
    throttle_classes = [LogoutRateThrottle]

    def post(self, request):
        refresh_token = request.data.get("refresh")

        if not refresh_token:
            return Response(
                {"detail": "Refresh token is required"},
                status=status.HTTP_400_BAD_REQUEST,
            )


class RegisterView(GenericAPIView):
    serializer_class = RegisterSerializer

    def post(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)

        if not serializer.is_valid():
            return Response(
                serializer.errors,
                status=status.HTTP_400_BAD_REQUEST,
            )

        email = serializer.validated_data["email"]

        if User.objects.filter(email__iexact=email).exists():
            return Response(
                {
                    "detail": (
                        "If registration is possible, "
                        "you will receive a verification email."
                    )
                },
                status=status.HTTP_202_ACCEPTED,
            )

        try:
            with transaction.atomic():
                user = serializer.save()
                transaction.on_commit(lambda: send_verification_email.delay(user.pk))

        except IntegrityError:
            if not User.objects.filter(email__iexact=email).exists():
                raise

        return Response(
            {
                "detail": (
                    "If registration is possible, "
                    "you will receive a verification email."
                )
            },
            status=status.HTTP_202_ACCEPTED,
        )


class VerifyEmailView(GenericAPIView):
    serializer_class = VerifyEmailSerializer

    def post(self, request):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        token = serializer.validated_data["token"]

        if not token:
            return Response(
                {"detail": "Token is required."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        user_id = verify_verification_token(token)

        if user_id is None:
            return Response(
                {"detail": "Invalid or expired token."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        user = User.objects.filter(pk=user_id).first()

        if user is None:
            return Response(
                {"detail": "Invalid or expired token."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        if not user.is_email_verified:
            user.is_email_verified = True
            user.save(update_fields=["is_email_verified"])

        return Response(
            {"detail": "Email successfully verified."},
            status=status.HTTP_200_OK,
        )


class ResendVerificationView(GenericAPIView):
    serializer_class = ResendVerificationSerializer

    def post(self, request):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        email = serializer.validated_data["email"].strip()

        user = User.objects.filter(
            email__iexact=email,
            is_email_verified=False,
        ).first()

        if user:
            transaction.on_commit(lambda: send_verification_email.delay(user.pk))

        return Response(
            {
                "detail": (
                    "If an unverified account exists, "
                    "a verification email will be sent."
                )
            },
            status=status.HTTP_200_OK,
        )


class MyProfileView(RetrieveUpdateAPIView):
    permission_classes = [IsAuthenticated]

    def get_serializer_class(self):
        if self.request.method == "PATCH":
            return UserProfileUpdateSerializer
        return UserProfileSerializer

    def get_object(self):
        return self.request.user


class PublicUserProfileView(RetrieveAPIView):
    permission_classes = [AllowAny]
    serializer_class = UserProfileSerializer

    def get_object(self):
        return get_object_or_404(
            User,
            username__iexact=self.kwargs["username"],
            is_active=True,
        )
