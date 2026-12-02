from django.contrib.auth import get_user_model, update_session_auth_hash
from django.contrib.auth import login as django_login
from django.db import IntegrityError, transaction
from django.shortcuts import get_object_or_404
from rest_framework import status
from rest_framework.generics import (
    GenericAPIView,
    RetrieveAPIView,
    RetrieveUpdateAPIView,
)
from rest_framework.parsers import FormParser, JSONParser, MultiPartParser
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework_simplejwt.exceptions import TokenError
from rest_framework_simplejwt.token_blacklist.models import (
    BlacklistedToken,
    OutstandingToken,
)
from rest_framework_simplejwt.tokens import RefreshToken
from rest_framework_simplejwt.views import TokenObtainPairView, TokenRefreshView

from .models import PersonalAccessToken
from .personal_tokens import (
    create_personal_access_token,
    revoke_personal_access_token,
)
from .serializers import (
    ChangeEmailSerializer,
    ChangePasswordSerializer,
    ConfirmEmailChangeSerializer,
    PersonalAccessTokenCreateSerializer,
    PersonalAccessTokenSerializer,
    RegisterSerializer,
    ResendVerificationSerializer,
    UserProfileSerializer,
    UserProfileUpdateSerializer,
    VerifyEmailSerializer,
)
from .tasks import (
    send_email_change_confirmation,
    send_verification_email,
)
from .throttles import (
    LoginRateThrottle,
    LogoutRateThrottle,
    RefreshRateThrottle,
)
from .tokens import (
    verify_email_change_token,
    verify_verification_token,
)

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

        try:
            token = RefreshToken(refresh_token)
            token.blacklist()
        except TokenError:
            return Response(
                {"detail": "Invalid or expired refresh token"},
                status=status.HTTP_400_BAD_REQUEST,
            )

        return Response(
            {"detail": "Successfully logged out"},
            status=status.HTTP_200_OK,
        )


class RegisterView(GenericAPIView):
    permission_classes = [AllowAny]
    authentication_classes = []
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
    permission_classes = [AllowAny]
    authentication_classes = []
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
    permission_classes = [AllowAny]
    authentication_classes = []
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
    serializer_class = UserProfileUpdateSerializer
    permission_classes = [IsAuthenticated]
    parser_classes = [MultiPartParser, FormParser, JSONParser]

    def get_serializer_class(self):
        if self.request.method in ["PATCH", "PUT"]:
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


class ChangePasswordView(GenericAPIView):
    serializer_class = ChangePasswordSerializer
    permission_classes = [IsAuthenticated]

    def post(self, request):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        user = request.user
        user.set_password(serializer.validated_data["new_password"])
        user.save(update_fields=["password"])

        # Invalidate all outstanding refresh tokens.
        outstanding_tokens = OutstandingToken.objects.filter(user=user)

        for token in outstanding_tokens:
            BlacklistedToken.objects.get_or_create(token=token)

        # Keep the current Django session authenticated.
        update_session_auth_hash(request._request, user)

        return Response(
            {"detail": "Password successfully changed."},
            status=status.HTTP_200_OK,
        )


class ChangeEmailView(GenericAPIView):
    serializer_class = ChangeEmailSerializer
    permission_classes = [IsAuthenticated]

    def post(self, request):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        new_email = serializer.validated_data["new_email"]
        user = request.user

        transaction.on_commit(
            lambda: send_email_change_confirmation.delay(
                user.pk,
                new_email,
            )
        )

        return Response(
            {"detail": ("If the request is valid, a confirmation email will be sent.")},
            status=status.HTTP_202_ACCEPTED,
        )


class ConfirmEmailChangeView(GenericAPIView):
    serializer_class = ConfirmEmailChangeSerializer
    permission_classes = [IsAuthenticated]

    def post(self, request):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        payload = verify_email_change_token(serializer.validated_data["token"])

        if payload is None:
            return Response(
                {"detail": "Invalid or expired token."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        if payload.get("user_id") != request.user.pk:
            return Response(
                {"detail": "Invalid or expired token."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        new_email = payload.get("new_email")
        current_email = payload.get("current_email")

        if not new_email or not current_email:
            return Response(
                {"detail": "Invalid or expired token."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        try:
            with transaction.atomic():
                user = User.objects.select_for_update().get(pk=request.user.pk)

                # Prevent reuse of an old confirmation token.
                if user.email.casefold() != current_email.casefold():
                    return Response(
                        {"detail": "Invalid or expired token."},
                        status=status.HTTP_400_BAD_REQUEST,
                    )

                if (
                    User.objects.filter(email__iexact=new_email)
                    .exclude(pk=user.pk)
                    .exists()
                ):
                    return Response(
                        {"detail": "This email is already in use."},
                        status=status.HTTP_400_BAD_REQUEST,
                    )

                user.email = new_email
                user.is_email_verified = True
                user.save(update_fields=["email", "is_email_verified"])

        except IntegrityError:
            return Response(
                {"detail": "This email is already in use."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        return Response(
            {"detail": "Email successfully changed."},
            status=status.HTTP_200_OK,
        )


class PersonalAccessTokenListCreateView(APIView):
    permission_classes = [IsAuthenticated]
    serializer_class = PersonalAccessTokenCreateSerializer
    permission_classes = [IsAuthenticated]

    def get(self, request):
        tokens = PersonalAccessToken.objects.filter(
            user=request.user,
        )

        serializer = PersonalAccessTokenSerializer(
            tokens,
            many=True,
        )

        return Response(serializer.data)

    def post(self, request):
        serializer = PersonalAccessTokenCreateSerializer(
            data=request.data,
        )
        serializer.is_valid(raise_exception=True)

        token, raw_token = create_personal_access_token(
            user=request.user,
            name=serializer.validated_data["name"],
            scopes=serializer.validated_data["scopes"],
            expires_at=serializer.validated_data.get("expires_at"),
        )

        return Response(
            {
                "token": raw_token,
                "access_token": PersonalAccessTokenSerializer(token).data,
            },
            status=status.HTTP_201_CREATED,
        )


class PersonalAccessTokenRevokeView(APIView):
    permission_classes = [IsAuthenticated]
    serializer_class = PersonalAccessTokenCreateSerializer
    permission_classes = [IsAuthenticated]

    def delete(self, request, pk):
        token = PersonalAccessToken.objects.filter(
            pk=pk,
            user=request.user,
        ).first()

        if token is None:
            return Response(
                {"detail": "Token not found."},
                status=status.HTTP_404_NOT_FOUND,
            )

        revoke_personal_access_token(token)

        return Response(status=status.HTTP_204_NO_CONTENT)
