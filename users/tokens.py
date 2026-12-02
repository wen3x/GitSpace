from django.core import signing

signer = signing.TimestampSigner()


def generate_verification_token(user):
    return signer.sign(str(user.pk))


def verify_verification_token(token):
    try:
        user_id = signer.unsign(token, max_age=86400)
    except signing.BadSignature:
        return None

    return user_id


def generate_email_change_token(user, new_email):
    return signing.dumps(
        {
            "user_id": user.pk,
            "current_email": user.email,
            "new_email": new_email,
        },
        salt="users.email_change",
    )


def verify_email_change_token(token):
    try:
        return signing.loads(
            token,
            salt="users.email_change",
            max_age=86400,
        )
    except signing.BadSignature:
        return None
