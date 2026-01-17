from fastapi import APIRouter, HTTPException, Request, BackgroundTasks, Depends
from typing import Dict, Any, Optional
import hmac
import hashlib
import json
from datetime import datetime
import asyncio

from ..auth import get_current_user
from ..config import settings
from ..git_utils import GitRepositoryManager
from ..qdrant_utils import QdrantManager
from ..embedding_utils import EmbeddingGenerator
from ..chunking_utils import CodeChunker
from ..change_detection_utils import ChangeDetectionManager
from ..project_classification_utils import ProjectClassifier
from ..language_framework_detection import LanguageFrameworkDetector
from ..database import db_manager

router = APIRouter()

class WebhookProcessor:
    """Handles processing of Git webhooks for incremental indexing."""

    def __init__(self):
        self.git_manager = GitRepositoryManager()
        self.qdrant_manager = QdrantManager()
        self.embedding_generator = EmbeddingGenerator()
        self.chunker = CodeChunker()
        self.change_detector = ChangeDetectionManager()
        self.classifier = ProjectClassifier()
        self.lang_framework_detector = LanguageFrameworkDetector()

    async def process_github_webhook(self, payload: Dict[str, Any], signature: Optional[str] = None) -> Dict[str, Any]:
        """Process GitHub webhook payload."""
        event_type = payload.get("action", "")
        repo_full_name = payload.get("repository", {}).get("full_name", "")

        if not repo_full_name:
            raise HTTPException(status_code=400, detail="Invalid repository information")

        # Extract repository ID from full name (this would need to be mapped in production)
        repo_id = repo_full_name.replace("/", "_")

        if event_type in ["push", "closed"] and payload.get("pull_request"):
            # Merge/Push event
            return await self._process_push_event(repo_id, payload)
        elif event_type == "push":
            # Direct push event
            return await self._process_push_event(repo_id, payload)
        else:
            return {"status": "ignored", "reason": f"Event type '{event_type}' not handled"}

    async def process_gitlab_webhook(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        """Process GitLab webhook payload."""
        event_type = payload.get("object_kind", "")
        repo_full_name = payload.get("project", {}).get("path_with_namespace", "")

        if not repo_full_name:
            raise HTTPException(status_code=400, detail="Invalid repository information")

        repo_id = repo_full_name.replace("/", "_")

        if event_type == "push":
            return await self._process_push_event(repo_id, payload)
        elif event_type == "merge_request" and payload.get("object_attributes", {}).get("action") in ["merge", "close"]:
            return await self._process_merge_event(repo_id, payload)
        else:
            return {"status": "ignored", "reason": f"Event type '{event_type}' not handled"}

    async def _process_push_event(self, repo_id: str, payload: Dict[str, Any]) -> Dict[str, Any]:
        """Process push events to update repository index incrementally."""
        try:
            # Get repository path (this would need proper path resolution in production)
            repo_path = f"/tmp/repos/{repo_id}"  # Placeholder

            # Use change detection system to identify what changed
            changes = await self.change_detector.get_repository_changes(repo_id, repo_path)

            if not changes.get("has_changes", False):
                return {
                    "status": "no_changes",
                    "repo_id": repo_id,
                    "reason": "Repository unchanged since last index"
                }

            if changes.get("is_first_index", False):
                # First time indexing - trigger full reindex
                update_result = await self._perform_incremental_update(repo_id, None, full_reindex=True)
                return {
                    "status": "first_index",
                    "repo_id": repo_id,
                    "update_result": update_result
                }

            # Get changed code files
            changed_files = changes.get("changed_files", [])
            code_files = self._filter_code_files(changed_files)

            if not code_files:
                return {
                    "status": "no_code_changes",
                    "repo_id": repo_id,
                    "changed_files": changed_files,
                    "reason": "No code files changed"
                }

            # Process incremental update
            update_result = await self._perform_incremental_update(repo_id, code_files)

            # Update change detection metadata
            current_commit = changes.get("current_commit", "unknown")
            indexed_files = {file_path: f"hash_{hash(file_path)}" for file_path in code_files}
            await self.change_detector.update_repository_index(repo_id, current_commit, indexed_files)

            return {
                "status": "processed",
                "repo_id": repo_id,
                "changes": changes,
                "code_files": code_files,
                "update_result": update_result
            }

        except Exception as e:
            return {"status": "error", "repo_id": repo_id, "error": str(e)}

    async def _process_merge_event(self, repo_id: str, payload: Dict[str, Any]) -> Dict[str, Any]:
        """Process merge request events."""
        # Similar to push events but for merged branches
        merge_request = payload.get("object_attributes", {})
        if merge_request.get("action") == "merge":
            # Trigger full re-indexing for merged changes
            return await self._perform_incremental_update(repo_id, None, full_reindex=True)
        else:
            return {"status": "ignored", "reason": "Non-merge action"}

    def _filter_code_files(self, files: list) -> list:
        """Filter files to only include code files that should be indexed."""
        code_extensions = {
            '.py', '.js', '.ts', '.java', '.cpp', '.c', '.h', '.hpp',
            '.cs', '.php', '.rb', '.go', '.rs', '.swift', '.kt', '.scala',
            '.sql', '.yaml', '.yml', '.json', '.xml', '.html', '.css'
        }

        # Exclude common non-code files
        exclude_patterns = {
            'package-lock.json', 'yarn.lock', 'requirements.txt',
            'Pipfile.lock', '.gitignore', 'README.md', 'CHANGELOG.md'
        }

        filtered = []
        for file_path in files:
            if any(file_path.endswith(ext) for ext in code_extensions):
                if not any(pattern in file_path for pattern in exclude_patterns):
                    filtered.append(file_path)

        return filtered

    async def _perform_incremental_update(self, repo_id: str, changed_files: Optional[list],
                                        full_reindex: bool = False) -> Dict[str, Any]:
        """Perform incremental update of repository index."""
        try:
            # Get repository path (this would need proper path resolution in production)
            repo_path = f"/tmp/repos/{repo_id}"  # Placeholder

            if full_reindex:
                # Full reindexing for major changes
                return await self._full_reindex_repository(repo_id, repo_path)
            else:
                # Incremental update
                return await self._incremental_update_files(repo_id, repo_path, changed_files)

        except Exception as e:
            return {"error": str(e), "update_type": "incremental" if not full_reindex else "full"}

    async def _incremental_update_files(self, repo_id: str, repo_path: str, changed_files: list) -> Dict[str, Any]:
        """Update index for specific changed files using chunk-level incremental updates."""
        total_stats = {
            "updated_files": 0,
            "removed_files": 0,
            "added_chunks": 0,
            "modified_chunks": 0,
            "removed_chunks": 0,
            "unchanged_chunks": 0,
            "updated_embeddings": 0,
            "errors": []
        }

        for file_path in changed_files:
            try:
                full_path = f"{repo_path}/{file_path}"
                file_exists = await self._file_exists(full_path)

                if not file_exists:
                    # File was deleted - remove from index
                    await self.qdrant_manager.delete_file_chunks(repo_id, file_path)
                    total_stats["removed_files"] += 1
                    continue

                # Get previously indexed chunks for this file
                old_chunks = await self._get_indexed_chunks_for_file(repo_id, file_path)

                # Perform incremental chunk update
                file_stats = await self.chunker.perform_incremental_chunk_update(
                    repo_id=repo_id,
                    file_path=full_path,
                    old_chunks=old_chunks,
                    embedding_generator=self.embedding_generator,
                    qdrant_manager=self.qdrant_manager
                )

                if file_stats.get("success", False):
                    total_stats["updated_files"] += 1
                    total_stats["added_chunks"] += file_stats.get("added_chunks", 0)
                    total_stats["modified_chunks"] += file_stats.get("modified_chunks", 0)
                    total_stats["removed_chunks"] += file_stats.get("removed_chunks", 0)
                    total_stats["unchanged_chunks"] += file_stats.get("unchanged_chunks", 0)
                    total_stats["updated_embeddings"] += file_stats.get("updated_embeddings", 0)
                else:
                    total_stats["errors"].append(f"Failed to update {file_path}: {file_stats.get('error', 'Unknown error')}")

            except Exception as e:
                total_stats["errors"].append(f"Error processing {file_path}: {str(e)}")
                continue

        total_stats["update_type"] = "incremental_chunk_level"
        return total_stats

    async def _get_indexed_chunks_for_file(self, repo_id: str, file_path: str) -> List[Dict[str, Any]]:
        """Retrieve previously indexed chunks for a specific file."""
        try:
            # Query Qdrant for chunks matching this file
            # This is a simplified implementation - in production you'd store chunk IDs
            all_chunks = await self.qdrant_manager.scroll_chunks(repo_id=repo_id)

            # Filter for this specific file
            file_chunks = [
                chunk for chunk in all_chunks
                if chunk.get("metadata", {}).get("file_path", "").endswith(file_path)
            ]

            return file_chunks

        except Exception as e:
            print(f"Error retrieving indexed chunks for {file_path}: {e}")
            return []

    async def _full_reindex_repository(self, repo_id: str, repo_path: str) -> Dict[str, Any]:
        """Perform full reindexing of repository."""
        try:
            # Classify the project first
            classification = await self.classifier.classify_project(repo_path, repo_id)

            # Store classification results in database
            db_manager.create_or_update_repository_index(
                repo_id=repo_id,
                project_type=classification.get("primary_type"),
                languages=classification.get("detected_languages"),
                frameworks=classification.get("detected_frameworks"),
                last_indexed_at=datetime.now(),
                is_indexed=True
            )

            # Clear existing index
            await self.qdrant_manager.delete_repository_embeddings(repo_id)

            # Reindex all files (this would be implemented similar to initial indexing)
            # For now, return placeholder with classification info
            return {
                "status": "full_reindex_triggered",
                "repo_id": repo_id,
                "update_type": "full",
                "classification": classification
            }

        except Exception as e:
            return {
                "status": "error",
                "repo_id": repo_id,
                "update_type": "full",
                "error": str(e)
            }

    async def _file_exists(self, file_path: str) -> bool:
        """Check if file exists (placeholder implementation)."""
        # In production, this would check actual file system
        return True

    async def _read_file_content(self, file_path: str) -> Optional[str]:
        """Read file content (placeholder implementation)."""
        # In production, this would read from actual file system
        return "// Placeholder file content"

webhook_processor = WebhookProcessor()

def verify_github_signature(payload: bytes, signature: str, secret: str) -> bool:
    """Verify GitHub webhook signature."""
    if not secret:
        return True  # Skip verification if no secret configured

    expected_signature = hmac.new(
        secret.encode(),
        payload,
        hashlib.sha256
    ).hexdigest()

    return hmac.compare_digest(f"sha256={expected_signature}", signature)

@router.post("/github/webhook")
async def github_webhook(
    request: Request,
    background_tasks: BackgroundTasks,
    x_hub_signature_256: Optional[str] = None,
    current_user: Dict[str, Any] = Depends(get_current_user)
):
    """Handle GitHub webhooks for repository updates."""
    try:
        payload = await request.body()
        payload_json = json.loads(payload.decode())

        # Verify signature if secret is configured
        if settings.github_webhook_secret:
            if not x_hub_signature_256:
                raise HTTPException(status_code=401, detail="Missing signature")
            if not verify_github_signature(payload, x_hub_signature_256, settings.github_webhook_secret):
                raise HTTPException(status_code=401, detail="Invalid signature")

        # Process webhook in background
        background_tasks.add_task(webhook_processor.process_github_webhook, payload_json)

        return {"status": "accepted", "event": payload_json.get("action", "unknown")}

    except json.JSONDecodeError:
        raise HTTPException(status_code=400, detail="Invalid JSON payload")
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Webhook processing failed: {str(e)}")

@router.post("/gitlab/webhook")
async def gitlab_webhook(
    request: Request,
    background_tasks: BackgroundTasks,
    x_gitlab_token: Optional[str] = None,
    current_user: Dict[str, Any] = Depends(get_current_user)
):
    """Handle GitLab webhooks for repository updates."""
    try:
        payload = await request.body()
        payload_json = json.loads(payload.decode())

        # Verify token if configured
        if settings.gitlab_webhook_secret and x_gitlab_token != settings.gitlab_webhook_secret:
            raise HTTPException(status_code=401, detail="Invalid token")

        # Process webhook in background
        background_tasks.add_task(webhook_processor.process_gitlab_webhook, payload_json)

        return {"status": "accepted", "event": payload_json.get("object_kind", "unknown")}

    except json.JSONDecodeError:
        raise HTTPException(status_code=400, detail="Invalid JSON payload")
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Webhook processing failed: {str(e)}")

@router.get("/webhooks/status")
async def get_webhook_status():
    """Get webhook processing status."""
    return {
        "webhooks_enabled": True,
        "supported_providers": ["github", "gitlab"],
        "endpoints": [
            "/api/v1/webhooks/github/webhook",
            "/api/v1/webhooks/gitlab/webhook"
        ]
    }
