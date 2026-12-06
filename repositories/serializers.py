from django.contrib.auth import get_user_model
from rest_framework import serializers

from .models import Collaborator, Repository
from .validators import validate_topics

User = get_user_model()


class RepositorySerializer(serializers.ModelSerializer):
    topics = serializers.ListField(
        child=serializers.CharField(max_length=35),
        required=False,
        allow_empty=True,
        max_length=20,
        validators=[validate_topics],
    )

    stars_count = serializers.IntegerField(read_only=True, default=0)

    class Meta:
        model = Repository
        fields = [
            "name",
            "description",
            "visibility",
            "default_branch",
            "is_archived",
            "topics",
            "stars_count",
        ]
        read_only_fields = ["is_archived"]


class CollaboratorSerializer(serializers.ModelSerializer):
    username = serializers.CharField(
        source="user.username",
        read_only=True,
    )

    class Meta:
        model = Collaborator
        fields = ["id", "username", "role"]


class AddCollaboratorSerializer(serializers.Serializer):
    username = serializers.CharField()
    role = serializers.ChoiceField(choices=["READ", "WRITE", "ADMIN"], default="READ")

    def validate_username(self, value):
        try:
            return User.objects.get(username__iexact=value)
        except User.DoesNotExist:
            raise serializers.ValidationError("Users not found") from None
