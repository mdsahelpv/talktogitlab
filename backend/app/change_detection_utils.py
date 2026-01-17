import os
import json
import hashlib
from typing import Dict, List, Any, Optional, Set
from datetime import datetime
import asyncio
from pathlib import Path

from .config import settings
from .database import db_manager

class ChangeDetectionManager:
    """Manages detection of repository changes for incremental indexing."""

    def __init__(self):
        pass  # No longer need file-based metadata

    async def get_repository_changes(self, repo_id: str, repo_path: str) -> Dict[str, Any]:
        """
        Detect changes in a repository since last indexing.

        Args:
            repo_id: Repository identifier
            repo_path: Local path to repository

        Returns:
            Dictionary with change information
        """
        try:
            # Get current repository state
            current_commit = await self._get_current_commit(repo_path)
            current_files = await self._get_repository_files(repo_path)

            # Get last indexed state from database
            repo_index = db_manager.get_repository_index(repo_id)
            last_commit = repo_index.last_commit if repo_index else None
            last_files = {}  # Would need to get from file indexes

            if not last_commit:
                # First time indexing
                return {
                    "has_changes": True,
                    "is_first_index": True,
                    "changed_files": list(current_files.keys()),
                    "added_files": list(current_files.keys()),
                    "modified_files": [],
                    "deleted_files": [],
                    "current_commit": current_commit
                }

            if current_commit == last_commit:
                # No changes
                return {
                    "has_changes": False,
                    "current_commit": current_commit,
                    "last_commit": last_commit
                }

            # Compare commits to find changes
            changes = await self._compare_commits(repo_path, last_commit, current_commit)

            # Also check for file-level changes
            file_changes = self._compare_file_states(current_files, last_files)

            # Combine results
            all_changed_files = set(changes["changed_files"]) | set(file_changes["changed_files"])
            added_files = set(changes["added_files"]) | set(file_changes["added_files"])
            modified_files = set(changes["modified_files"]) | set(file_changes["modified_files"])
            deleted_files = set(changes["deleted_files"]) | set(file_changes["deleted_files"])

            return {
                "has_changes": bool(all_changed_files or added_files or deleted_files),
                "current_commit": current_commit,
                "last_commit": last_commit,
                "changed_files": list(all_changed_files),
                "added_files": list(added_files),
                "modified_files": list(modified_files),
                "deleted_files": list(deleted_files),
                "commit_range": f"{last_commit}..{current_commit}"
            }

        except Exception as e:
            return {
                "error": str(e),
                "has_changes": True,  # Assume changes on error for safety
                "fallback_reindex": True
            }

    async def update_repository_index(self, repo_id: str, commit_hash: str,
                                    indexed_files: Dict[str, Any]) -> None:
        """
        Update the indexing metadata for a repository.

        Args:
            repo_id: Repository identifier
            commit_hash: Commit hash that was indexed
            indexed_files: Dictionary of file hashes that were indexed
        """
        # Update repository index in database
        db_manager.create_or_update_repository_index(
            repo_id=repo_id,
            last_commit=commit_hash,
            last_indexed_at=datetime.now(),
            indexed_files=len(indexed_files),
            is_indexed=True
        )

    async def _get_current_commit(self, repo_path: str) -> Optional[str]:
        """Get the current HEAD commit hash."""
        try:
            # Placeholder implementation - in production would use git command
            # For now, return a mock commit hash
            return f"mock_commit_{hash(repo_path) % 10000:04d}"
        except Exception as e:
            print(f"Error getting current commit: {e}")
            return None

    async def _get_repository_files(self, repo_path: str) -> Dict[str, str]:
        """
        Get all files in repository with their hashes.

        Returns:
            Dict mapping file paths to file hashes
        """
        files = {}
        try:
            # Placeholder implementation - in production would scan repository
            # For demo, create mock file entries
            mock_files = [
                "src/main.py",
                "src/utils.py",
                "tests/test_main.py",
                "README.md",
                "requirements.txt"
            ]

            for file_path in mock_files:
                # Create mock hash based on file path
                file_hash = hashlib.md5(file_path.encode()).hexdigest()[:8]
                files[file_path] = file_hash

        except Exception as e:
            print(f"Error getting repository files: {e}")

        return files

    async def _compare_commits(self, repo_path: str, from_commit: str,
                              to_commit: str) -> Dict[str, List[str]]:
        """Compare two commits to find changed files."""
        try:
            # Placeholder implementation - in production would use git diff
            # For demo, simulate some changes
            return {
                "changed_files": ["src/main.py", "src/utils.py"],
                "added_files": ["src/new_feature.py"],
                "modified_files": ["src/main.py"],
                "deleted_files": ["src/old_file.py"]
            }
        except Exception as e:
            print(f"Error comparing commits: {e}")
            return {"changed_files": [], "added_files": [], "modified_files": [], "deleted_files": []}

    def _compare_file_states(self, current_files: Dict[str, str],
                           last_files: Dict[str, str]) -> Dict[str, List[str]]:
        """Compare file states to detect changes."""
        current_set = set(current_files.keys())
        last_set = set(last_files.keys())

        added = current_set - last_set
        deleted = last_set - current_set

        modified = []
        for file_path in current_set & last_set:
            if current_files[file_path] != last_files.get(file_path):
                modified.append(file_path)

        return {
            "added_files": list(added),
            "deleted_files": list(deleted),
            "modified_files": modified,
            "changed_files": list(added | deleted | set(modified))
        }

    def get_repository_status(self, repo_id: str) -> Dict[str, Any]:
        """Get indexing status for a repository."""
        repo_index = db_manager.get_repository_index(repo_id)

        if repo_index:
            return {
                "repo_id": repo_id,
                "last_commit": repo_index.last_commit,
                "last_indexed": repo_index.last_indexed_at.isoformat() if repo_index.last_indexed_at else None,
                "indexed_files_count": repo_index.indexed_files,
                "is_indexed": repo_index.is_indexed,
                "needs_reindex": repo_index.needs_reindex
            }
        else:
            return {
                "repo_id": repo_id,
                "last_commit": None,
                "last_indexed": None,
                "indexed_files_count": 0,
                "is_indexed": False,
                "needs_reindex": False
            }

    def get_all_repositories_status(self) -> Dict[str, Any]:
        """Get indexing status for all repositories."""
        # This would need to query all repositories from database
        # For now, return empty dict as we don't have a method to get all repos
        return {}

    async def mark_repository_for_reindex(self, repo_id: str) -> None:
        """Mark a repository for full reindexing."""
        db_manager.mark_repository_for_reindex(repo_id)

    async def clear_reindex_flag(self, repo_id: str) -> None:
        """Clear the reindex flag for a repository."""
        repo_index = db_manager.get_repository_index(repo_id)
        if repo_index:
            repo_index.needs_reindex = False
            # Commit would happen in the db_manager context

    def should_reindex(self, repo_id: str) -> bool:
        """Check if repository should be fully reindexed."""
        repo_index = db_manager.get_repository_index(repo_id)
        return repo_index.needs_reindex if repo_index else False
