from urllib.parse import quote

from django.http import Http404, HttpResponse
from rest_framework import status
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from users.permissions import HasTokenScope

from .services import (
    get_accessible_repository,
    get_branch,
    get_commit_detail,
    get_commit_diff,
    get_commit_history,
    get_compare_diff,
    get_contents,
    get_git_repository,
    get_languages,
    get_raw_file,
    get_readme,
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


class LanguagesView(RepositoryGitAPIView):
    def get(self, request, username, repo_name):
        repository, git_repo = self.get_git_repository()

        return Response(get_languages(git_repo, repository.pk))


class ReadmeView(RepositoryGitAPIView):
    def get(self, request, username, repo_name):
        _, git_repo = self.get_git_repository()

        content = get_readme(git_repo)

        return HttpResponse(
            content,
            content_type="text/plain; charset=utf-8",
        )


class CommitsView(RepositoryGitAPIView):
    def get(self, request, *args, **kwargs):
        repository, git_repo = self.get_git_repository()

        ref = request.query_params.get("ref") or None
        path = request.query_params.get("path") or None
        page = request.query_params.get("page") or None

        try:
            per_page = int(request.query_params.get("per_page", 20))
        except (TypeError, ValueError):
            return Response(
                {"detail": "per_page must be an integer"},
                status=status.HTTP_400_BAD_REQUEST,
            )

        try:
            data = get_commit_history(
                git_repo,
                ref=ref,
                path=path,
                page=page,
                per_page=per_page,
            )
        except ValueError as exc:
            return Response(
                {"detail": str(exc)},
                status=status.HTTP_400_BAD_REQUEST,
            )
        except Http404:
            # Пустой репозиторий без явно указанного ref.
            if not ref and not page and not path:
                return Response(
                    {
                        "commits": [],
                        "next_cursor": None,
                    }
                )

            raise

        return Response(data)


class CommitDetailView(RepositoryGitAPIView):
    def get(self, request, *args, **kwargs):
        _, git_repo = self.get_git_repository()

        data = get_commit_detail(
            git_repo,
            self.kwargs["sha"],
        )

        return Response(data)


class CommitDiffView(RepositoryGitAPIView):
    def get(self, request, *args, **kwargs):
        _, git_repo = self.get_git_repository()

        data = get_commit_diff(
            git_repo,
            self.kwargs["sha"],
        )

        return Response(data)


class CompareDiffView(RepositoryGitAPIView):
    def get(self, request, *args, **kwargs):
        _, git_repo = self.get_git_repository()

        refs = self.kwargs["refs"].rstrip("/")

        if refs.count("...") != 1:
            return Response(
                {"detail": "Expected compare/{base}...{head}"},
                status=status.HTTP_400_BAD_REQUEST,
            )

        base, head = refs.split("...", 1)

        if not base or not head:
            return Response(
                {"detail": "Both base and head references are required"},
                status=status.HTTP_400_BAD_REQUEST,
            )

        try:
            data = get_compare_diff(git_repo, base, head)
        except Http404:
            raise

        return Response(data)
