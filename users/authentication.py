from rest_framework.authentication import (
    BaseAuthentication,
    get_authorization_header,
)
from rest_framework.exceptions import AuthenticationFailed

from .personal_tokens import authenticate_token


class PersonalAccessTokenAuthentication(BaseAuthentication):
    keyword = b"bearer"
    token_prefix = "gsp_"

    def authenticate(self, request):
        auth = get_authorization_header(request).split()

        if not auth or auth[0].lower() != self.keyword:
            return None
        if len(auth) != 2:
            return None
        try:
            raw_token = auth[1].decode("utf-8")
        except UnicodeDecodeError:
            return None
        if not raw_token.startswith(self.token_prefix):
            return None

        token = authenticate_token(raw_token)

        if token is None:
            raise AuthenticationFailed("Invalid or expired personal access token.")

        return token.user, token

    def authenticate_header(self, request):
        return "Bearer"
