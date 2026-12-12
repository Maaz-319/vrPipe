from langchain_core.runnables import RunnableConfig

from app.services.github import GitHubService

GITHUB_CONFIG_KEY = "github"


class MissingGitHubError(KeyError):
    """The graph ran without a GitHub service in `config["configurable"]`."""


def github_from(config: RunnableConfig) -> GitHubService:
    """The GitHub service `integrate` uses to open the PR."""
    github = config.get("configurable", {}).get(GITHUB_CONFIG_KEY)
    if github is None:
        raise MissingGitHubError(GITHUB_CONFIG_KEY)
    return github
