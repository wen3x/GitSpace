from django.contrib.auth import get_user_model
from django.db import IntegrityError, transaction
from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import APIView

from .serializers import RegisterSerializer
from .tasks import send_verification_email
from .tokens import verify_verification_token

User = get_user_model()


class RegisterView(APIView):
    def post(self, request):
        serializer = RegisterSerializer(data=request.data)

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
            if User.objects.filter(email__iexact=email).exists():
                pass
            else:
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


class VerifyEmailView(APIView):
    def post(self, request):
        token = request.data.get("token")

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


class ResendVerificationView(APIView):
    def post(self, request):
        email = request.data.get("email", "").strip()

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
