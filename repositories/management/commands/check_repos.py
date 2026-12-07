from pathlib import Path

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError

from repositories.models import Repository


class Command(BaseCommand):
    help = "Check consistency between repository records and disk storage."

    def handle(self, *args, **options):
        root = Path(settings.REPOSITORIES_ROOT).resolve()

        repositories = {
            repo_id: deleted_at
            for repo_id, deleted_at in Repository.objects.values_list(
                "pk",
                "deleted_at",
            )
        }

        active_missing = []
        deleted_missing = []

        for repo_id, deleted_at in repositories.items():
            repo_dir = root / str(repo_id // 1000) / f"{repo_id}.git"

            if not repo_dir.is_dir() or repo_dir.is_symlink():
                if deleted_at is None:
                    active_missing.append(repo_id)
                else:
                    deleted_missing.append(repo_id)

        orphan_directories = []
        invalid_directories = []

        if root.exists():
            for repo_dir in root.glob("*/*.git"):
                if not repo_dir.is_dir() or repo_dir.is_symlink():
                    continue

                try:
                    repo_id = int(repo_dir.stem)
                except ValueError:
                    invalid_directories.append(repo_dir)
                    continue

                if repo_id <= 0 or repo_dir.parent.name != str(repo_id // 1000):
                    invalid_directories.append(repo_dir)
                    continue

                if repo_id not in repositories:
                    orphan_directories.append(repo_id)

        self.stdout.write("Repository storage check:")

        self.stdout.write(
            f"Active records without directories: {active_missing or 'none'}"
        )
        self.stdout.write(
            f"Soft-deleted records without directories: {deleted_missing or 'none'}"
        )
        self.stdout.write(
            f"Directories without database records: {orphan_directories or 'none'}"
        )
        self.stdout.write(
            "Directories with invalid paths: "
            f"{[str(path.relative_to(root)) for path in invalid_directories] or 'none'}"
        )

        if active_missing or orphan_directories or invalid_directories:
            raise CommandError("Repository storage inconsistencies found.")

        self.stdout.write(self.style.SUCCESS("Repository storage is consistent."))
