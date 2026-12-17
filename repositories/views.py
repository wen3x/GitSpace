from django.contrib.auth import get_user_model
from django.db import transaction
from django.db.models import Count
from django.shortcuts import get_object_or_404
from rest_framework import status
from rest_framework.generics import (
    CreateAPIView,
    DestroyAPIView,
    ListAPIView,
    RetrieveAPIView,
    UpdateAPIView,
)
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from repositories.services.lifecycle import (
    create_repository,
    soft_delete_repository,
)
from users.permissions import HasTokenScope

from .models import Collaborator, Repository, Star
from .permissions import Repo_Permission, can_admin, can_read
from .serializers import (
    AddCollaboratorSerializer,
    CollaboratorSerializer,
    RepositorySerializer,
)

User = get_user_model()


class CreateRepository(CreateAPIView):
    queryset = Repository.objects.all()
    serializer_class = RepositorySerializer
    permission_classes = [IsAuthenticated]

    def perform_create(self, serializer):
        repository = create_repository(
            owner=self.request.user,
            **serializer.validated_data,
        )
        serializer.instance = repository


class RepositoryList(ListAPIView):
    serializer_class = RepositorySerializer
    permission_classes = [IsAuthenticated, HasTokenScope]
    required_scope = "repo:read"

    def get_queryset(self):
        return Repository.objects.filter(
            owner=self.request.user,
            deleted_at__isnull=True,
        )


class RepositoryDetail(RetrieveAPIView):
    serializer_class = RepositorySerializer
    permission_classes = [IsAuthenticated, HasTokenScope]
    required_scope = "repo:read"

    def get_object(self):
        obj = get_object_or_404(
            Repository,
            owner__username__iexact=self.kwargs["username"],
            name__iexact=self.kwargs["repo_name"],
            deleted_at__isnull=True,
        )
        self.check_object_permissions(self.request, obj)
        return obj


class RepositoryUpdate(UpdateAPIView):
    serializer_class = RepositorySerializer
    permission_classes = [IsAuthenticated, HasTokenScope, Repo_Permission]
    required_scope = "repo:write"

    def get_object(self):
        obj = get_object_or_404(
            Repository,
            owner__username__iexact=self.kwargs["username"],
            name__iexact=self.kwargs["repo_name"],
            deleted_at__isnull=True,
        )
        self.check_object_permissions(self.request, obj)
        return obj


class RepositoryArchive(APIView):
    permission_classes = [IsAuthenticated, HasTokenScope]
    required_scope = "repo:admin"

    def post(self, request, username, repo_name):
        return self.set_archive_status(
            request,
            username,
            repo_name,
            is_archived=True,
        )

    def delete(self, request, username, repo_name):
        return self.set_archive_status(
            request,
            username,
            repo_name,
            is_archived=False,
        )

    def set_archive_status(self, request, username, repo_name, is_archived):
        repository = get_object_or_404(
            Repository,
            owner__username__iexact=username,
            name__iexact=repo_name,
            deleted_at__isnull=True,
        )

        if not can_admin(request.user, repository):
            return Response(
                {"detail": "Permission denied"},
                status=status.HTTP_403_FORBIDDEN,
            )

        repository.is_archived = is_archived
        repository.save(update_fields=["is_archived"])

        return Response(
            RepositorySerializer(repository).data,
            status=status.HTTP_200_OK,
        )


class RepositoryTransfer(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request, username, repo_name):
        repository = get_object_or_404(
            Repository,
            owner__username__iexact=username,
            name__iexact=repo_name,
            deleted_at__isnull=True,
        )

        if repository.owner_id != request.user.id:
            return Response(
                {"detail": "Only the owner can transfer this repository"},
                status=status.HTTP_403_FORBIDDEN,
            )

        if repository.is_archived:
            return Response(
                {"detail": "Unarchive the repository before transferring it"},
                status=status.HTTP_403_FORBIDDEN,
            )

        new_owner_username = request.data.get("new_owner")
        confirmation = request.data.get("confirmation")

        if not isinstance(new_owner_username, str) or not new_owner_username.strip():
            return Response(
                {"new_owner": "This field is required"},
                status=status.HTTP_400_BAD_REQUEST,
            )

        if confirmation != repository.name:
            return Response(
                {"confirmation": "Repository name confirmation does not match"},
                status=status.HTTP_400_BAD_REQUEST,
            )

        new_owner = User.objects.filter(
            username__iexact=new_owner_username.strip()
        ).first()

        if new_owner is None:
            return Response(
                {"new_owner": "User not found"},
                status=status.HTTP_404_NOT_FOUND,
            )

        if new_owner.pk == repository.owner_id:
            return Response(
                {"new_owner": "This user is already the repository owner"},
                status=status.HTTP_400_BAD_REQUEST,
            )

        conflict_exists = Repository.objects.filter(
            owner=new_owner,
            name__iexact=repository.name,
            deleted_at__isnull=True,
        ).exists()

        if conflict_exists:
            return Response(
                {"detail": "New owner already has a repository with this name"},
                status=status.HTTP_409_CONFLICT,
            )

        with transaction.atomic():
            repository.owner = new_owner
            repository.save(update_fields=["owner"])

        return Response(
            RepositorySerializer(repository).data,
            status=status.HTTP_200_OK,
        )


class RepositoryDelete(DestroyAPIView):
    serializer_class = RepositorySerializer
    permission_classes = [IsAuthenticated, HasTokenScope]
    required_scope = "repo:admin"

    def get_object(self):
        obj = get_object_or_404(
            Repository,
            owner__username__iexact=self.kwargs["username"],
            name__iexact=self.kwargs["repo_name"],
            deleted_at__isnull=True,
        )

        if obj.owner_id != self.request.user.id:
            from rest_framework.exceptions import PermissionDenied

            raise PermissionDenied("Only the owner can delete this repository")

        return obj

    def destroy(self, request, *args, **kwargs):
        instance = self.get_object()

        confirmation = request.data.get("confirmation")
        expected_confirmation = f"{instance.owner.username}/{instance.name}"

        if confirmation != expected_confirmation:
            return Response(
                {
                    "confirmation": (
                        f"Enter the full repository name: {expected_confirmation}"
                    )
                },
                status=status.HTTP_400_BAD_REQUEST,
            )

        self.perform_destroy(instance)
        return Response(status=status.HTTP_204_NO_CONTENT)

    def perform_destroy(self, instance):
        soft_delete_repository(instance)


class RepositoryCollaborators(APIView):
    permission_classes = [IsAuthenticated, HasTokenScope]
    required_scope = {
        "GET": "repo:read",
        "POST": "repo:admin",
        "DELETE": "repo:admin",
    }

    def get_repository(self, username, repo_name):
        return get_object_or_404(
            Repository,
            owner__username__iexact=username,
            name__iexact=repo_name,
            deleted_at__isnull=True,
        )

    def get(self, request, username, repo_name):
        repository = self.get_repository(username, repo_name)

        if not can_read(request.user, repository):
            return Response(
                {"detail": "Permission denied"},
                status=status.HTTP_403_FORBIDDEN,
            )

        collaborators = Collaborator.objects.filter(
            repository=repository
        ).select_related("user")

        return Response(CollaboratorSerializer(collaborators, many=True).data)

    def post(self, request, username, repo_name):
        repository = self.get_repository(username, repo_name)

        if repository.is_archived:
            return Response(
                {"detail": "Archived repository is read-only"},
                status=status.HTTP_403_FORBIDDEN,
            )

        if not can_admin(request.user, repository):
            return Response(
                {"detail": "Permission denied"},
                status=status.HTTP_403_FORBIDDEN,
            )

        serializer = AddCollaboratorSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        user = serializer.validated_data["username"]
        role = serializer.validated_data["role"]

        if user == repository.owner:
            return Response(
                {"detail": "Repository owner cannot be a collaborator"},
                status=status.HTTP_400_BAD_REQUEST,
            )

        collaborator, created = Collaborator.objects.update_or_create(
            repository=repository,
            user=user,
            defaults={"role": role},
        )

        return Response(
            CollaboratorSerializer(collaborator).data,
            status=(status.HTTP_201_CREATED if created else status.HTTP_200_OK),
        )

    def delete(self, request, username, repo_name):
        repository = self.get_repository(username, repo_name)

        if repository.is_archived:
            return Response(
                {"detail": "Archived repository is read-only"},
                status=status.HTTP_403_FORBIDDEN,
            )

        if not can_admin(request.user, repository):
            return Response(
                {"detail": "Permission denied"},
                status=status.HTTP_403_FORBIDDEN,
            )

        serializer = AddCollaboratorSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        user = serializer.validated_data["username"]

        deleted, _ = Collaborator.objects.filter(
            repository=repository,
            user=user,
        ).delete()

        if not deleted:
            return Response(
                {"detail": "Collaborator not found"},
                status=status.HTTP_404_NOT_FOUND,
            )

        return Response(status=status.HTTP_204_NO_CONTENT)


class RepositoryStar(APIView):
    permission_classes = [IsAuthenticated, HasTokenScope]
    required_scope = {
        "GET": "repo:read",
        "POST": "repo:write",
        "DELETE": "repo:write",
    }

    def get_repository(self, username, repo_name):
        repository = get_object_or_404(
            Repository.objects.filter(deleted_at__isnull=True),
            owner__username=username,
            name=repo_name,
        )

        if not can_read(self.request.user, repository):
            from rest_framework.exceptions import PermissionDenied

            raise PermissionDenied("You do not have access to this repository.")

        return repository

    def get(self, request, username, repo_name):
        repository = self.get_repository(username, repo_name)
        starred = Star.objects.filter(
            user=request.user,
            repository=repository,
        ).exists()

        return Response({"starred": starred})

    def post(self, request, username, repo_name):
        repository = self.get_repository(username, repo_name)

        Star.objects.get_or_create(
            user=request.user,
            repository=repository,
        )

        repository = Repository.objects.annotate(
            stars_count=Count("stars"),
        ).get(pk=repository.pk)

        return Response(
            {
                "starred": True,
                "stars_count": repository.stars_count,
            },
            status=status.HTTP_200_OK,
        )

    def delete(self, request, username, repo_name):
        repository = self.get_repository(username, repo_name)

        Star.objects.filter(
            user=request.user,
            repository=repository,
        ).delete()

        repository = Repository.objects.annotate(
            stars_count=Count("stars"),
        ).get(pk=repository.pk)

        return Response(
            {
                "starred": False,
                "stars_count": repository.stars_count,
            },
            status=status.HTTP_200_OK,
        )


class StarredRepositories(APIView):
    permission_classes = [IsAuthenticated, HasTokenScope]
    required_scope = "repo:read"

    def get(self, request):
        repositories = (
            Repository.objects.filter(
                stars__user=request.user,
                deleted_at__isnull=True,
            )
            .annotate(stars_count=Count("stars"))
            .order_by("-created_at")
        )

        serializer = RepositorySerializer(repositories, many=True)
        return Response(serializer.data)
