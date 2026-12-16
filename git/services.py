import mimetypes
from pathlib import PurePosixPath

import pygit2 as pygit
from django.core.cache import cache
from django.http import Http404

from repositories.models import Repository
from repositories.permissions import can_read
from repositories.services.storage import repo_path

MAX_CONTENT_SIZE = 1024 * 1024
BINARY_CHECK_SIZE = 8 * 1024
MAX_DIFF_FILES = 100
MAX_DIFF_LINES = 5000

LANGUAGES_CACHE_TIMEOUT = 60 * 60

LANGUAGE_BY_EXTENSION = {
    ".py": "Python",
    ".pyi": "Python",
    ".pyw": "Python",
    ".pyx": "Cython",
    ".js": "JavaScript",
    ".jsx": "JavaScript",
    ".mjs": "JavaScript",
    ".cjs": "JavaScript",
    ".ts": "TypeScript",
    ".tsx": "TypeScript",
    ".mts": "TypeScript",
    ".cts": "TypeScript",
    ".html": "HTML",
    ".htm": "HTML",
    ".css": "CSS",
    ".scss": "SCSS",
    ".sass": "Sass",
    ".less": "Less",
    ".java": "Java",
    ".kt": "Kotlin",
    ".kts": "Kotlin",
    ".swift": "Swift",
    ".go": "Go",
    ".rs": "Rust",
    ".c": "C",
    ".h": "C",
    ".cc": "C++",
    ".cpp": "C++",
    ".cxx": "C++",
    ".hpp": "C++",
    ".hh": "C++",
    ".cs": "C#",
    ".c++": "C++",
    ".hxx": "C++",
    ".h++": "C++",
    ".zig": "Zig",
    ".nim": "Nim",
    ".v": "V",
    ".d": "D",
    ".asm": "Assembly",
    ".s": "Assembly",
    ".rb": "Ruby",
    ".php": "PHP",
    ".sh": "Shell",
    ".bash": "Shell",
    ".sql": "SQL",
    ".json": "JSON",
    ".yaml": "YAML",
    ".yml": "YAML",
    ".toml": "TOML",
    ".xml": "XML",
    ".md": "Markdown",
    ".vue": "Vue",
    ".svelte": "Svelte",
    ".dart": "Dart",
    ".ex": "Elixir",
    ".exs": "Elixir",
    ".erl": "Erlang",
    ".hs": "Haskell",
    ".lua": "Lua",
    ".pl": "Perl",
    ".r": "R",
    ".zsh": "Shell",
    ".fish": "Fish",
    ".ps1": "PowerShell",
    ".psm1": "PowerShell",
    ".bat": "Batchfile",
    ".cmd": "Batchfile",
    ".tf": "HCL",
    ".hcl": "HCL",
    ".nix": "Nix",
    ".cmake": "CMake",
    "Dockerfile": "Dockerfile",
    ".dockerfile": "Dockerfile",
    ".jsonc": "JSON",
    ".json5": "JSON5",
    ".ini": "INI",
    ".cfg": "INI",
    ".conf": "INI",
    ".env": "Dotenv",
    ".graphql": "GraphQL",
    ".gql": "GraphQL",
    ".proto": "Protocol Buffers",
    ".mdx": "MDX",
    ".rst": "reStructuredText",
    ".tex": "TeX",
    ".adoc": "AsciiDoc",
    ".rmd": "RMarkdown",
    ".jl": "Julia",
    ".wls": "Wolfram",
    ".f": "Fortran",
    ".f90": "Fortran",
    ".f95": "Fortran",
}


def get_git_repository(repository: Repository) -> pygit.Repository:
    # Open the repository's bare Git storage.
    try:
        path = repo_path(repository)

        if not path.is_dir():
            raise Http404("Git repository storage was not found.") from None

        git_repo = pygit.Repository(str(path))

        if not git_repo.is_bare:
            raise Http404("Repository storage is not a bare Git repository.") from None

        return git_repo

    except Http404:
        raise
    except (ValueError, pygit.GitError, OSError) as exc:
        raise Http404("Git repository storage is unavailable.") from exc


def get_accessible_repository(user, username: str, repo_name: str) -> Repository:
    # Resolve a repository and enforce its read permissions.
    from django.shortcuts import get_object_or_404

    repository = get_object_or_404(
        Repository.objects.select_related("owner"),
        owner__username__iexact=username,
        name__iexact=repo_name,
        deleted_at__isnull=True,
    )

    if not can_read(user, repository):
        raise Http404("Repository not found.") from None

    return repository


def get_branch(git_repo: pygit.Repository, branch_name: str):
    # Return a local branch reference or None.
    if not branch_name or "\x00" in branch_name:
        return None

    reference_name = f"refs/heads/{branch_name}"

    try:
        return git_repo.lookup_reference(reference_name)
    except (KeyError, pygit.GitError):
        return None


def get_reference_commit(git_repo: pygit.Repository, reference):
    # Peel a reference to a commit. Return None for unborn/non-commit refs.
    try:
        return reference.peel(pygit.Commit)
    except (KeyError, ValueError, TypeError, pygit.GitError):
        return None


def serialize_commit(commit: pygit.Commit) -> dict:
    author = commit.author

    return {
        "sha": str(commit.id),
        "message": commit.message,
        "author": {
            "name": author.name,
            "email": author.email,
            "date": author.time,
        },
    }


def serialize_branch(git_repo: pygit.Repository, reference) -> dict:
    commit = get_reference_commit(git_repo, reference)

    return {
        "name": reference.shorthand.removeprefix("refs/heads/"),
        "commit": serialize_commit(commit) if commit else None,
        "protected": False,
    }


def serialize_tag(git_repo: pygit.Repository, reference) -> dict:
    commit = get_reference_commit(git_repo, reference)

    return {
        "name": reference.shorthand.removeprefix("refs/tags/"),
        "commit": serialize_commit(commit) if commit else None,
    }


def list_branches(git_repo: pygit.Repository) -> list[dict]:
    branches = []

    for reference_name in git_repo.raw_listall_references():
        name = reference_name.decode("utf-8", errors="replace")

        if not name.startswith("refs/heads/"):
            continue

        try:
            reference = git_repo.lookup_reference(name)
        except (KeyError, pygit.GitError):
            continue

        branches.append(serialize_branch(git_repo, reference))

    return sorted(branches, key=lambda item: item["name"])


def list_tags(git_repo: pygit.Repository) -> list[dict]:
    tags = []

    for reference_name in git_repo.raw_listall_references():
        name = reference_name.decode("utf-8", errors="replace")

        if not name.startswith("refs/tags/"):
            continue

        try:
            reference = git_repo.lookup_reference(name)
        except (KeyError, pygit.GitError):
            continue

        tags.append(serialize_tag(git_repo, reference))

    return sorted(tags, key=lambda item: item["name"])


def branch_exists(repository: Repository, branch_name: str) -> bool:
    # Check that a local branch exists in the repository storage.
    if not branch_name or "\x00" in branch_name:
        return False

    try:
        git_repo = get_git_repository(repository)
    except Http404:
        return False

    return get_branch(git_repo, branch_name) is not None


def normalize_git_path(path):
    # Validate and normalize a path inside a Git repository.
    if not isinstance(path, str):
        raise ValueError("Invalid path")

    path = path.replace("\\", "/").strip("/")

    if not path:
        return ""

    parts = path.split("/")

    if any(part in ("", ".", "..") for part in parts):
        raise ValueError("Invalid path")

    return str(PurePosixPath(*parts))


def resolve_commit(git_repo, ref=None):
    # Resolve a Git reference to a commit.
    if not ref:
        ref = "HEAD"

    try:
        obj = git_repo.revparse_single(ref)
    except (KeyError, ValueError, pygit.GitError, Http404):
        raise Http404("Reference not found") from None

    if isinstance(obj, pygit.Tag):
        obj = obj.peel(pygit.Commit)

    if not isinstance(obj, pygit.Commit):
        raise Http404("Commit not found") from None

    return obj


def get_tree_entry(commit, path):
    # Resolve a path inside a commit tree.
    if not path:
        return commit.tree

    current = commit.tree

    for part in path.split("/"):
        try:
            current = current[part]
        except (KeyError, TypeError):
            raise Http404("Path not found") from None

        if isinstance(current, pygit.TreeEntry):
            current = git_repo_lookup(current)  # replaced below

    return current


def git_repo_lookup(entry):
    # Resolve a tree entry to its Git object.
    raise NotImplementedError


def serialize_tree_entry(entry, path=""):
    # Serialize a tree entry into API metadata.
    return {
        "name": entry.name,
        "path": path,
        "type": "dir" if entry.type == "tree" else "file",
        "sha": str(entry.id),
        "mode": f"{entry.filemode:o}",
    }


def list_directory(tree, parent_path=""):
    # List files and directories in a Git tree.
    result = []

    for entry in tree:
        entry_path = f"{parent_path}/{entry.name}" if parent_path else entry.name

        result.append(serialize_tree_entry(entry, entry_path))

    return result


def serialize_file(blob, path):
    content = blob.data
    is_binary = b"\0" in content[:BINARY_CHECK_SIZE]
    is_large = len(content) > MAX_CONTENT_SIZE
    truncated = is_binary or is_large

    result = {
        "name": PurePosixPath(path).name,
        "path": path,
        "sha": str(blob.id),
        "size": len(content),
        "type": "file",
        "encoding": None if is_binary else "utf-8",
        "truncated": truncated,
    }

    if truncated:
        return result

    result["content"] = content.decode("utf-8")
    return result


def get_contents(git_repo, path="", ref=None):
    # Get directory listing or file contents.
    try:
        path = normalize_git_path(path)
    except ValueError:
        raise Http404("Invalid path") from None
    try:
        commit = resolve_commit(git_repo, ref)
    except (KeyError, ValueError, pygit.GitError, Http404):
        if not ref and not path:
            return {
                "type": "dir",
                "path": "",
                "entries": [],
            }
        raise Http404("Reference not found") from None

    if not path:
        return {
            "type": "dir",
            "path": "",
            "entries": list_directory(commit.tree),
        }

    current = commit.tree
    parts = path.split("/")

    for index, part in enumerate(parts):
        try:
            entry = current[part]
        except (KeyError, TypeError):
            raise Http404("Path not found") from None

        obj = git_repo[entry.id]

        if index < len(parts) - 1:
            if not isinstance(obj, pygit.Tree):
                raise Http404("Not a directory") from None
            current = obj
            continue

        if isinstance(obj, pygit.Tree):
            return {
                "type": "dir",
                "path": path,
                "entries": list_directory(obj, path),
            }

        if isinstance(obj, pygit.Blob):
            return serialize_file(obj, path)

        raise Http404("Unsupported Git object") from None

    raise Http404("Path not found") from None


def get_raw_file(git_repo, path, ref=None):
    # Retrieve raw file bytes and MIME type.
    path = normalize_git_path(path)

    if not path:
        raise Http404("File path required") from None

    commit = resolve_commit(git_repo, ref)
    current = commit.tree

    parts = path.split("/")

    for index, part in enumerate(parts):
        try:
            entry = current[part]
        except (KeyError, TypeError):
            raise Http404("File not found") from None

        obj = git_repo[entry.id]

        if index < len(parts) - 1:
            if not isinstance(obj, pygit.Tree):
                raise Http404("Not a directory") from None
            current = obj
            continue

        if not isinstance(obj, pygit.Blob):
            raise Http404("Not a file") from None

        mime_type = mimetypes.guess_type(path)[0] or "application/octet-stream"

        return obj.data, mime_type, PurePosixPath(path).name

    raise Http404("File not found") from None


def _collect_language_stats(git_repo, tree, stats):
    for entry in tree:
        obj = git_repo[entry.id]

        if isinstance(obj, pygit.Tree):
            _collect_language_stats(git_repo, obj, stats)
            continue

        if not isinstance(obj, pygit.Blob):
            continue

        extension = PurePosixPath(entry.name).suffix.lower()
        language = LANGUAGE_BY_EXTENSION.get(extension)

        if language:
            stats[language] = stats.get(language, 0) + obj.size


def _calculate_language_stats(git_repo, commit):
    stats = {}
    _collect_language_stats(git_repo, commit.tree, stats)

    return dict(
        sorted(
            stats.items(),
            key=lambda item: (-item[1], item[0]),
        )
    )


def get_languages(git_repo, repository_id):
    try:
        commit = resolve_commit(git_repo)
    except Http404:
        return {}

    cache_key = f"git:languages:{repository_id}:{commit.id}"
    cached_stats = cache.get(cache_key)

    if cached_stats is not None:
        return cached_stats

    stats = _calculate_language_stats(git_repo, commit)

    cache.set(
        cache_key,
        stats,
        timeout=LANGUAGES_CACHE_TIMEOUT,
    )

    return stats


def get_readme(git_repo):
    commit = resolve_commit(git_repo)

    for filename in ("README.md", "README", "readme.md"):
        try:
            entry = commit.tree[filename]
        except KeyError:
            continue

        obj = git_repo[entry.id]

        if isinstance(obj, pygit.Blob):
            return obj.data

    raise Http404("README not found")


def serialize_commit_with_parents(commit: pygit.Commit) -> dict:
    data = serialize_commit(commit)
    data["parents"] = [str(parent.id) for parent in commit.parents]
    return data


def _path_matches(changed_path: str, path: str) -> bool:
    return changed_path == path or changed_path.startswith(path + "/")


def _commit_changes_path(commit: pygit.Commit, path: str) -> bool:
    if commit.parents:
        diff = commit.tree.diff_to_tree(commit.parents[0].tree)
    else:
        diff = commit.tree.diff_to_tree()

    for delta in diff.deltas:
        old_path = delta.old_file.path
        new_path = delta.new_file.path

        if _path_matches(old_path, path) or _path_matches(new_path, path):
            return True

    return False


def get_commit_history(
    git_repo,
    ref=None,
    path=None,
    page=None,
    per_page=20,
):
    if not 1 <= per_page <= 100:
        raise ValueError("per_page must be between 1 and 100")

    if path:
        normalized_path = PurePosixPath(path)

        if normalized_path.is_absolute() or ".." in normalized_path.parts:
            raise ValueError("Invalid path")

        path = str(normalized_path)

    start_commit = resolve_commit(git_repo, ref)
    sort_mode = pygit.GIT_SORT_TOPOLOGICAL | pygit.GIT_SORT_TIME
    commits = git_repo.walk(start_commit.id, sort_mode)

    result = []
    cursor_found = page is None

    for commit in commits:
        if path and not _commit_changes_path(commit, path):
            continue

        commit_sha = str(commit.id)

        if not cursor_found:
            if commit_sha == page:
                cursor_found = True
            continue

        result.append(commit)

        if len(result) > per_page:
            break

    if not cursor_found:
        raise ValueError("Invalid commit cursor")

    has_more = len(result) > per_page
    result = result[:per_page]

    return {
        "commits": [serialize_commit_with_parents(commit) for commit in result],
        "next_cursor": str(result[-1].id) if has_more and result else None,
    }


def get_commit_detail(git_repo, sha):
    commit = resolve_commit(git_repo, sha)
    return serialize_commit_with_parents(commit)


def _diff_status(status):
    statuses = {
        pygit.GIT_DELTA_ADDED: "added",
        pygit.GIT_DELTA_DELETED: "deleted",
        pygit.GIT_DELTA_MODIFIED: "modified",
        pygit.GIT_DELTA_RENAMED: "renamed",
        pygit.GIT_DELTA_COPIED: "copied",
        pygit.GIT_DELTA_TYPECHANGE: "typechange",
        pygit.GIT_DELTA_UNTRACKED: "untracked",
        pygit.GIT_DELTA_IGNORED: "ignored",
        pygit.GIT_DELTA_CONFLICTED: "conflicted",
    }
    return statuses.get(status, "unknown")


def _is_binary_delta(delta):
    return bool(delta.flags & pygit.GIT_DIFF_FLAG_BINARY)


def _decode_diff_text(value):
    if isinstance(value, bytes):
        return value.decode("utf-8", errors="replace")
    return value


def _serialize_diff_line(line):
    return {
        "origin": line.origin,
        "content": _decode_diff_text(line.content),
        "old_lineno": line.old_lineno or None,
        "new_lineno": line.new_lineno or None,
    }


def _serialize_diff_hunk(hunk, remaining_lines):
    lines = []
    truncated = False

    for line in hunk.lines:
        if len(lines) >= remaining_lines:
            truncated = True
            break

        lines.append(_serialize_diff_line(line))

    return {
        "old_start": hunk.old_start,
        "old_lines": hunk.old_lines,
        "new_start": hunk.new_start,
        "new_lines": hunk.new_lines,
        "header": _decode_diff_text(hunk.header),
        "lines": lines,
    }, truncated


def _get_patch_line_stats(patch):
    additions = 0
    deletions = 0

    if _is_binary_delta(patch.delta):
        return additions, deletions

    for hunk in patch.hunks:
        for line in hunk.lines:
            if line.origin == "+":
                additions += 1
            elif line.origin == "-":
                deletions += 1

    return additions, deletions


def serialize_diff(diff, max_files=MAX_DIFF_FILES, max_lines=MAX_DIFF_LINES):
    diff.find_similar(flags=pygit.GIT_DIFF_FIND_RENAMES)

    patches = list(diff)
    files = []
    remaining_lines = max_lines
    truncated = len(patches) > max_files

    for patch in patches[:max_files]:
        delta = patch.delta
        binary = _is_binary_delta(delta)
        hunks = []

        if not binary and remaining_lines > 0:
            for hunk in patch.hunks:
                serialized_hunk, hunk_truncated = _serialize_diff_hunk(
                    hunk,
                    remaining_lines,
                )
                hunks.append(serialized_hunk)

                used_lines = len(serialized_hunk["lines"])
                remaining_lines -= used_lines

                if hunk_truncated:
                    truncated = True
                    break

        elif not binary and patch.hunks:
            truncated = True

        additions, deletions = _get_patch_line_stats(patch)

        old_path = delta.old_file.path or None
        new_path = delta.new_file.path or None

        if delta.status == pygit.GIT_DELTA_ADDED:
            old_path = None
        elif delta.status == pygit.GIT_DELTA_DELETED:
            new_path = None

        files.append(
            {
                "status": _diff_status(delta.status),
                "old_path": old_path,
                "new_path": new_path,
                "additions": additions,
                "deletions": deletions,
                "binary": binary,
                "hunks": hunks,
            }
        )

        if remaining_lines <= 0 and not binary:
            if len(files) < len(patches):
                truncated = True
            break

    return {
        "files": files,
        "truncated": truncated,
    }


def get_commit_diff(git_repo, sha):
    commit = resolve_commit(git_repo, sha)

    if commit.parents:
        diff = commit.tree.diff_to_tree(commit.parents[0].tree)
    else:
        # Compare the empty tree against the root commit tree.
        empty_tree_id = git_repo.TreeBuilder().write()
        empty_tree = git_repo.get(empty_tree_id)
        diff = empty_tree.diff_to_tree(commit.tree)

    return serialize_diff(diff)


def get_compare_diff(git_repo, base, head):
    base_commit = resolve_commit(git_repo, base)
    head_commit = resolve_commit(git_repo, head)

    diff = base_commit.tree.diff_to_tree(head_commit.tree)

    return serialize_diff(diff)
