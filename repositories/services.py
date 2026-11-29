import logging

git_logger = logging.getLogger("git")


def clone_repository(repo_url):
    git_logger.info(
        "Cloning repository",
        extra={
            "repository_url": repo_url,
            "operation": "clone",
        },
    )

    # Clone logic soon
