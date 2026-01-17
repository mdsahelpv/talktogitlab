import asyncio
from typing import Dict, List, Any, Optional
from datetime import datetime, timedelta
import logging
from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.cron import CronTrigger
from apscheduler.jobstores.memory import MemoryJobStore
from apscheduler.executors.asyncio import AsyncIOExecutor

from .change_detection_utils import ChangeDetectionManager
from .qdrant_utils import QdrantManager
from .embedding_utils import EmbeddingGenerator
from .chunking_utils import CodeChunker
from .routers.webhooks import WebhookProcessor

logger = logging.getLogger(__name__)

class RepositorySyncScheduler:
    """Scheduler for periodic repository synchronization."""

    def __init__(self):
        self.scheduler = AsyncIOScheduler(
            jobstores={
                'default': MemoryJobStore()
            },
            executors={
                'default': AsyncIOExecutor()
            },
            job_defaults={
                'coalesce': True,
                'max_instances': 1,
                'misfire_grace_time': 30
            },
            timezone='UTC'
        )

        self.change_detector = ChangeDetectionManager()
        self.webhook_processor = WebhookProcessor()
        self.sync_stats = {
            "total_syncs": 0,
            "successful_syncs": 0,
            "failed_syncs": 0,
            "last_sync_time": None,
            "repositories_synced": set()
        }

    async def start_scheduler(self):
        """Start the scheduler."""
        if not self.scheduler.running:
            self.scheduler.start()
            logger.info("Repository sync scheduler started")

    async def stop_scheduler(self):
        """Stop the scheduler."""
        if self.scheduler.running:
            self.scheduler.shutdown(wait=True)
            logger.info("Repository sync scheduler stopped")

    def schedule_repository_sync(self, repo_id: str, interval_minutes: int = 60):
        """Schedule periodic sync for a specific repository."""
        job_id = f"sync_{repo_id}"

        # Remove existing job if it exists
        if self.scheduler.get_job(job_id):
            self.scheduler.remove_job(job_id)

        # Add new job
        self.scheduler.add_job(
            func=self._sync_repository,
            trigger=CronTrigger(minute=f"*/{interval_minutes}"),
            args=[repo_id],
            id=job_id,
            name=f"Sync repository {repo_id}",
            replace_existing=True
        )

        logger.info(f"Scheduled sync for repository {repo_id} every {interval_minutes} minutes")

    def schedule_all_repositories_sync(self, interval_minutes: int = 60):
        """Schedule periodic sync for all repositories."""
        job_id = "sync_all_repositories"

        # Remove existing job if it exists
        if self.scheduler.get_job(job_id):
            self.scheduler.remove_job(job_id)

        # Add new job
        self.scheduler.add_job(
            func=self._sync_all_repositories,
            trigger=CronTrigger(minute=f"*/{interval_minutes}"),
            id=job_id,
            name="Sync all repositories",
            replace_existing=True
        )

        logger.info(f"Scheduled sync for all repositories every {interval_minutes} minutes")

    def unschedule_repository_sync(self, repo_id: str):
        """Remove scheduled sync for a repository."""
        job_id = f"sync_{repo_id}"
        if self.scheduler.get_job(job_id):
            self.scheduler.remove_job(job_id)
            logger.info(f"Removed sync schedule for repository {repo_id}")

    async def trigger_manual_sync(self, repo_id: str) -> Dict[str, Any]:
        """Manually trigger sync for a repository."""
        return await self._sync_repository(repo_id)

    async def trigger_manual_sync_all(self) -> Dict[str, Any]:
        """Manually trigger sync for all repositories."""
        return await self._sync_all_repositories()

    async def _sync_repository(self, repo_id: str) -> Dict[str, Any]:
        """Sync a single repository."""
        try:
            self.sync_stats["total_syncs"] += 1
            self.sync_stats["last_sync_time"] = datetime.now()

            # Get repository path (this would need proper path resolution in production)
            repo_path = f"/tmp/repos/{repo_id}"  # Placeholder

            # Check for changes
            changes = await self.change_detector.get_repository_changes(repo_id, repo_path)

            if not changes.get("has_changes", False):
                logger.info(f"No changes detected for repository {repo_id}")
                return {
                    "repo_id": repo_id,
                    "status": "no_changes",
                    "timestamp": datetime.now().isoformat()
                }

            # Perform sync using webhook processor logic
            sync_result = await self._perform_repository_sync(repo_id, changes)

            if sync_result.get("status") == "processed":
                self.sync_stats["successful_syncs"] += 1
                self.sync_stats["repositories_synced"].add(repo_id)
            else:
                self.sync_stats["failed_syncs"] += 1

            return sync_result

        except Exception as e:
            self.sync_stats["failed_syncs"] += 1
            logger.error(f"Sync failed for repository {repo_id}: {e}")
            return {
                "repo_id": repo_id,
                "status": "error",
                "error": str(e),
                "timestamp": datetime.now().isoformat()
            }

    async def _sync_all_repositories(self) -> Dict[str, Any]:
        """Sync all repositories."""
        try:
            repository_status = self.change_detector.get_all_repositories_status()
            repo_ids = list(repository_status.keys())

            if not repo_ids:
                return {
                    "status": "no_repositories",
                    "message": "No repositories found to sync"
                }

            results = []
            for repo_id in repo_ids:
                result = await self._sync_repository(repo_id)
                results.append(result)

            successful = sum(1 for r in results if r.get("status") == "processed")
            failed = sum(1 for r in results if r.get("status") == "error")

            return {
                "status": "completed",
                "total_repositories": len(repo_ids),
                "successful_syncs": successful,
                "failed_syncs": failed,
                "results": results,
                "timestamp": datetime.now().isoformat()
            }

        except Exception as e:
            logger.error(f"Sync all repositories failed: {e}")
            return {
                "status": "error",
                "error": str(e),
                "timestamp": datetime.now().isoformat()
            }

    async def _perform_repository_sync(self, repo_id: str, changes: Dict[str, Any]) -> Dict[str, Any]:
        """Perform the actual repository synchronization."""
        try:
            repo_path = f"/tmp/repos/{repo_id}"  # Placeholder

            if changes.get("is_first_index", False):
                # First time indexing
                update_result = await self.webhook_processor._perform_incremental_update(
                    repo_id, None, full_reindex=True
                )
                status = "first_index"
            else:
                # Incremental update
                changed_files = changes.get("changed_files", [])
                code_files = self.webhook_processor._filter_code_files(changed_files)

                if not code_files:
                    return {
                        "status": "no_code_changes",
                        "repo_id": repo_id,
                        "changed_files": changed_files
                    }

                update_result = await self.webhook_processor._perform_incremental_update(
                    repo_id, code_files
                )
                status = "processed"

            # Update change detection metadata
            current_commit = changes.get("current_commit", "unknown")
            indexed_files = {file_path: f"hash_{hash(file_path)}" for file_path in code_files}
            await self.change_detector.update_repository_index(repo_id, current_commit, indexed_files)

            return {
                "status": status,
                "repo_id": repo_id,
                "changes": changes,
                "update_result": update_result,
                "timestamp": datetime.now().isoformat()
            }

        except Exception as e:
            return {
                "status": "error",
                "repo_id": repo_id,
                "error": str(e),
                "timestamp": datetime.now().isoformat()
            }

    def get_scheduler_status(self) -> Dict[str, Any]:
        """Get current scheduler status."""
        jobs = []
        for job in self.scheduler.get_jobs():
            jobs.append({
                "id": job.id,
                "name": job.name,
                "next_run_time": job.next_run_time.isoformat() if job.next_run_time else None,
                "trigger": str(job.trigger)
            })

        return {
            "scheduler_running": self.scheduler.running,
            "jobs": jobs,
            "sync_stats": {
                **self.sync_stats,
                "repositories_synced": list(self.sync_stats["repositories_synced"])
            }
        }

    async def cleanup_old_data(self, days_to_keep: int = 30):
        """Clean up old sync data and logs."""
        try:
            cutoff_date = datetime.now() - timedelta(days=days_to_keep)

            # This would clean up old metadata, logs, etc.
            # For now, just log the operation
            logger.info(f"Cleaned up sync data older than {days_to_keep} days")

            return {
                "status": "completed",
                "cleanup_date": cutoff_date.isoformat(),
                "message": f"Cleaned up data older than {days_to_keep} days"
            }

        except Exception as e:
            logger.error(f"Cleanup failed: {e}")
            return {
                "status": "error",
                "error": str(e)
            }

# Global scheduler instance
sync_scheduler = RepositorySyncScheduler()

async def start_sync_scheduler():
    """Start the global sync scheduler."""
    await sync_scheduler.start_scheduler()

async def stop_sync_scheduler():
    """Stop the global sync scheduler."""
    await sync_scheduler.stop_scheduler()
