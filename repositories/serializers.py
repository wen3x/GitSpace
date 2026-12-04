from rest_framework import serializers

from .models import Repository


class RepositorySerializer(serializers.ModelSerializer):
    class Meta:
        model = Repository
        fields = [
            "name",
            "description",
            "visibility",
            "default_branch",
            "is_archived",
        ]
