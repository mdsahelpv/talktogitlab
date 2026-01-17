import os
import tempfile
from pathlib import Path
from git import Repo, GitCommandError
from typing import Optional
import shutil

class RepositoryCloner:
    def __init__(self, base_dir: Optional[str] = None):
        self.base_dir = Path(base_dir) if base_dir else Path(tempfile.gettempdir()) / "repo_clones"

    async def clone_shallow(self, repo_url: str, branch: str = "main", depth: int = 1) -> str:
        """
        Clone a repository with shallow depth for faster cloning.

        Args:
            repo_url: Git repository URL
            branch: Branch to clone (default: main)
            depth: Clone depth (default: 1 for shallowest)

        Returns:
            Path to cloned repository

        Raises:
            GitCommandError: If cloning fails
        """
        # Create unique directory for this repo
        repo_name = self._extract_repo_name(repo_url)
        clone_dir = self.base_dir / repo_name
        clone_dir.mkdir(parents=True, exist_ok=True)

        try:
            # Clone with shallow depth
            repo = Repo.clone_from(
                repo_url,
                clone_dir,
                branch=branch,
                depth=depth,
                single_branch=True
            )

            return str(clone_dir)

        except GitCommandError as e:
            # Clean up on failure
            if clone_dir.exists():
                shutil.rmtree(clone_dir)
            raise e

    def _extract_repo_name(self, repo_url: str) -> str:
        """Extract repository name from URL."""
        # Handle GitHub and GitLab URLs
        if repo_url.endswith('.git'):
            repo_url = repo_url[:-4]

        parts = repo_url.rstrip('/').split('/')
        if len(parts) >= 2:
            owner = parts[-2]
            name = parts[-1]
            return f"{owner}_{name}"
        else:
            # Fallback: use last part as name
            return parts[-1]

    def cleanup_repo(self, repo_path: str):
        """Remove cloned repository."""
        path = Path(repo_path)
        if path.exists():
            shutil.rmtree(path)

    def get_repo_info(self, repo_path: str) -> dict:
        """Get basic information about cloned repository."""
        repo = Repo(repo_path)
        return {
            "commit": repo.head.commit.hexsha,
            "branch": repo.active_branch.name,
            "remote_url": repo.remotes.origin.url,
            "last_commit_date": repo.head.commit.committed_datetime.isoformat()
        }
