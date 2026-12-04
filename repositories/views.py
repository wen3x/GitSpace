from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework.generics import (
    CreateAPIView,
    DestroyAPIView,
    ListAPIView,
    RetrieveAPIView,
    UpdateAPIView,
)
from rest_framework.permissions import IsAuthenticated

from .models import Repository
from .serializers import RepositorySerializer


class CreateRepository(CreateAPIView):
    queryset = Repository.objects.all()
    serializer_class = RepositorySerializer
    permission_classes = [IsAuthenticated]

    def perform_create(self, serializer):
        serializer.save(owner=self.request.user)


class RepositoryList(ListAPIView):
    serializer_class = RepositorySerializer
    permission_classes = [IsAuthenticated]

    def get_queryset(self):
        return Repository.objects.filter(
            owner=self.request.user,
            deleted_at__isnull=True,
        )


class RepositoryDetail(RetrieveAPIView):
    serializer_class = RepositorySerializer
    permission_classes = [IsAuthenticated]

    def get_object(self):
        return get_object_or_404(
            Repository,
            owner__username=self.kwargs["username"],
            name=self.kwargs["repo_name"],
            deleted_at__isnull=True,
        )


class RepositoryUpdate(UpdateAPIView):
    serializer_class = RepositorySerializer
    permission_classes = [IsAuthenticated]

    def get_object(self):
        return get_object_or_404(
            Repository,
            owner=self.request.user,
            owner__username=self.kwargs["username"],
            name=self.kwargs["repo_name"],
            deleted_at__isnull=True,
        )


class RepositoryDelete(DestroyAPIView):
    serializer_class = RepositorySerializer
    permission_classes = [IsAuthenticated]

    def get_object(self):
        return get_object_or_404(
            Repository,
            owner=self.request.user,
            owner__username=self.kwargs["username"],
            name=self.kwargs["repo_name"],
            deleted_at__isnull=True,
        )

    def perform_destroy(self, instance):
        instance.deleted_at = timezone.now()
        instance.save(update_fields=["deleted_at"])
