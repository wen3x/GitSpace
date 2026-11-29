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
