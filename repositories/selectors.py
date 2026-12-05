from django.http import Http404
from django.shortcuts import get_object_or_404

from .models import Repository
from .permissions import can_read


def get_repo_or_404(request, owner, name):
    repo = get_object_or_404(
        Repository.objects.select_related("owner"),
        owner__username=owner,
        name__iexact=name,
        deleted_at__isnull=True,
    )

    if not can_read(request.user, repo):
        raise Http404

    return repo
