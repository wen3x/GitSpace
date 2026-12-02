from celery import shared_task
from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.mail import send_mail

from .tokens import (
    generate_email_change_token,
    generate_verification_token,
)

User = get_user_model()


@shared_task
def send_verification_email(user_id):
    try:
        user = User.objects.get(pk=user_id)
    except User.DoesNotExist:
        return

    token = generate_verification_token(user)

    send_mail(
        subject="Verify your email",
        message=f"Your verification token: {token}",
        from_email=settings.DEFAULT_FROM_EMAIL,
        recipient_list=[user.email],
    )


@shared_task
def send_email_change_confirmation(user_id, new_email):
    try:
        user = User.objects.get(pk=user_id)
    except User.DoesNotExist:
        return

    token = generate_email_change_token(user, new_email)

    send_mail(
        subject="Confirm your new email",
        message=(
            "You requested to change your GitSpace email.\n\n"
            f"Your confirmation token: {token}\n\n"
            "This token expires in 24 hours."
        ),
        from_email=settings.DEFAULT_FROM_EMAIL,
        recipient_list=[new_email],
    )


@shared_task
def ping():
    return "йцу"
