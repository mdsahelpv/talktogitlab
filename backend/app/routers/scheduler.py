from fastapi import APIRouter, HTTPException, BackgroundTasks, Depends
from typing import Dict, Any, Optional
from ..auth import get_current_user
from ..scheduler import sync_scheduler

router = APIRouter()

@router.post("/schedule/repository/{repo_id}")
async def schedule_repository_sync(
    repo_id: str,
    interval_minutes: int = 60,
    current_user: Dict[str, Any] = Depends(get_current_user)
):
    """Schedule periodic sync for a specific repository."""
    try:
        if interval_minutes < 5:
            raise HTTPException(status_code=400, detail="Interval must be at least 5 minutes")

        sync_scheduler.schedule_repository_sync(repo_id, interval_minutes)

        return {
            "status": "scheduled",
            "repo_id": repo_id,
            "interval_minutes": interval_minutes,
            "message": f"Repository {repo_id} scheduled for sync every {interval_minutes} minutes"
        }

    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to schedule sync: {str(e)}")

@router.post("/schedule/all")
async def schedule_all_repositories_sync(
    interval_minutes: int = 60,
    current_user: Dict[str, Any] = Depends(get_current_user)
):
    """Schedule periodic sync for all repositories."""
    try:
        if interval_minutes < 5:
            raise HTTPException(status_code=400, detail="Interval must be at least 5 minutes")

        sync_scheduler.schedule_all_repositories_sync(interval_minutes)

        return {
            "status": "scheduled",
            "interval_minutes": interval_minutes,
            "message": f"All repositories scheduled for sync every {interval_minutes} minutes"
        }

    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to schedule sync: {str(e)}")

@router.delete("/schedule/repository/{repo_id}")
async def unschedule_repository_sync(
    repo_id: str,
    current_user: Dict[str, Any] = Depends(get_current_user)
):
    """Remove scheduled sync for a repository."""
    try:
        sync_scheduler.unschedule_repository_sync(repo_id)

        return {
            "status": "unscheduled",
            "repo_id": repo_id,
            "message": f"Repository {repo_id} sync schedule removed"
        }

    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to unschedule sync: {str(e)}")

@router.post("/sync/repository/{repo_id}")
async def trigger_manual_sync(
    repo_id: str,
    background_tasks: BackgroundTasks,
    current_user: Dict[str, Any] = Depends(get_current_user)
):
    """Manually trigger sync for a repository."""
    try:
        # Run in background to avoid blocking
        background_tasks.add_task(sync_scheduler.trigger_manual_sync, repo_id)

        return {
            "status": "triggered",
            "repo_id": repo_id,
            "message": f"Manual sync triggered for repository {repo_id}"
        }

    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to trigger sync: {str(e)}")

@router.post("/sync/all")
async def trigger_manual_sync_all(
    background_tasks: BackgroundTasks,
    current_user: Dict[str, Any] = Depends(get_current_user)
):
    """Manually trigger sync for all repositories."""
    try:
        # Run in background to avoid blocking
        background_tasks.add_task(sync_scheduler.trigger_manual_sync_all)

        return {
            "status": "triggered",
            "message": "Manual sync triggered for all repositories"
        }

    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to trigger sync: {str(e)}")

@router.get("/status")
async def get_scheduler_status(
    current_user: Dict[str, Any] = Depends(get_current_user)
):
    """Get current scheduler status and sync statistics."""
    try:
        return sync_scheduler.get_scheduler_status()

    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to get status: {str(e)}")

@router.post("/cleanup")
async def cleanup_old_data(
    days_to_keep: int = 30,
    current_user: Dict[str, Any] = Depends(get_current_user)
):
    """Clean up old sync data and logs."""
    try:
        result = await sync_scheduler.cleanup_old_data(days_to_keep)

        return {
            "status": "completed",
            "cleanup_result": result
        }

    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Cleanup failed: {str(e)}")
