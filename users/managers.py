from django.contrib.auth.models import UserManager


class CaseInsensitiveUserManager(UserManager):

    def get_by_natural_key(self, username):
        return self.get(
            username__iexact=username
        )

    async def aget_by_natural_key(self, username):
        return await self.aget(
            username__iexact=username
        )