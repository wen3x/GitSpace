from urllib.parse import quote

from django.http import Http404, HttpResponse
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from users.permissions import HasTokenScope

from .services import (
    get_accessible_repository,
    get_branch,
    get_contents,
    get_git_repository,
    get_raw_file,
    get_reference_commit,
    list_branches,
    list_tags,
    serialize_branch,
)


class RepositoryGitAPIView(APIView):
    permission_classes = [AllowAny, HasTokenScope]
    required_scope = "repo:read"

    def get_repository(self):
        return get_accessible_repository(
            self.request.user,
            self.kwargs["username"],
            self.kwargs["repo_name"],
        )

    def get_git_repository(self):
        repository = self.get_repository()
        return repository, get_git_repository(repository)


class BranchListView(RepositoryGitAPIView):
    def get(self, request, username, repo_name):
        _, git_repo = self.get_git_repository()
        return Response(list_branches(git_repo))


class BranchDetailView(RepositoryGitAPIView):
    def get(self, request, username, repo_name, ref):
        _, git_repo = self.get_git_repository()

        branch = get_branch(git_repo, ref)
        if branch is None:
            raise Http404("Branch not found.")

        data = serialize_branch(git_repo, branch)
        commit = get_reference_commit(git_repo, branch)

        data["commit"] = (
            {
                **data["commit"],
                "parents": [str(parent.id) for parent in commit.parents],
            }
            if commit
            else None
        )

        return Response(data)


class TagListView(RepositoryGitAPIView):
    def get(self, request, username, repo_name):
        _, git_repo = self.get_git_repository()
        return Response(list_tags(git_repo))


class ContentsView(RepositoryGitAPIView):
    def get(self, request, username, repo_name, path=""):
        _, git_repo = self.get_git_repository()

        data = get_contents(
            git_repo,
            path=path,
            ref=request.query_params.get("ref"),
        )

        return Response(data)


class RawFileView(RepositoryGitAPIView):
    def get(self, request, username, repo_name, path):
        _, git_repo = self.get_git_repository()

        content, mime_type, filename = get_raw_file(
            git_repo,
            path=path,
            ref=request.query_params.get("ref"),
        )

        response = HttpResponse(content, content_type=mime_type)
        response["Content-Disposition"] = f"inline; filename*=UTF-8''{quote(filename)}"

        return response
