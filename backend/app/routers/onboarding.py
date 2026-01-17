"""
Onboarding and tutorial API endpoints.

This module provides endpoints for managing user onboarding flows,
tutorials, and learning progress tracking.
"""

from typing import List, Dict, Any, Optional
from fastapi import APIRouter, HTTPException, Depends, Query
from sqlalchemy.orm import Session
import logging

from ..database import get_db
from ..onboarding import (
    get_onboarding_manager, get_tutorial_manager,
    OnboardingStep, TutorialType, check_onboarding_completion,
    get_recommended_tutorials
)
from ..audit import audit_manager

logger = logging.getLogger(__name__)

router = APIRouter(
    prefix="/api/v1/onboarding",
    tags=["Onboarding & Tutorials"],
    responses={404: {"description": "Not found"}},
)


# Dependency to get user ID from request context
def get_current_user_id() -> str:
    """Get current user ID from request context."""
    # This would be replaced with actual auth dependency
    # For now, return a placeholder
    return "current_user_id"


@router.get("/status")
async def get_onboarding_status(
    user_id: str = Depends(get_current_user_id),
    db: Session = Depends(get_db)
):
    """
    Get the current onboarding status for the authenticated user.

    Returns comprehensive onboarding progress information.
    """
    try:
        manager = get_onboarding_manager()
        status = manager.get_onboarding_status(user_id)

        # Audit the access
        audit_manager.log_request_response(
            operation="onboarding.status.get",
            action="read",
            request=None,
            response={"status": "success"},
            resource_type="onboarding",
            resource_id=user_id
        )

        return status

    except Exception as e:
        logger.error(f"Failed to get onboarding status for user {user_id}: {e}")
        raise HTTPException(status_code=500, detail="Internal server error")


@router.post("/start")
async def start_onboarding(
    user_id: str = Depends(get_current_user_id),
    db: Session = Depends(get_db)
):
    """
    Start the onboarding process for the authenticated user.

    Initializes onboarding progress and returns the first step.
    """
    try:
        manager = get_onboarding_manager()
        result = manager.start_onboarding(user_id)

        # Audit the onboarding start
        audit_manager.log_request_response(
            operation="onboarding.start",
            action="create",
            request=None,
            response={"status": "started"},
            resource_type="onboarding",
            resource_id=user_id
        )

        return result

    except Exception as e:
        logger.error(f"Failed to start onboarding for user {user_id}: {e}")
        raise HTTPException(status_code=500, detail="Failed to start onboarding")


@router.post("/progress")
async def update_onboarding_progress(
    step: str,
    completed: bool = False,
    user_id: str = Depends(get_current_user_id),
    db: Session = Depends(get_db)
):
    """
    Update onboarding progress for the authenticated user.

    Args:
        step: The onboarding step being updated
        completed: Whether the step is being marked as completed
    """
    try:
        # Validate step
        try:
            OnboardingStep(step)
        except ValueError:
            raise HTTPException(status_code=400, detail=f"Invalid onboarding step: {step}")

        manager = get_onboarding_manager()
        result = manager.update_progress(user_id, step, completed)

        # Audit the progress update
        audit_manager.log_request_response(
            operation="onboarding.progress.update",
            action="update",
            request={"step": step, "completed": completed},
            response={"status": "updated"},
            resource_type="onboarding",
            resource_id=user_id
        )

        return result

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Failed to update onboarding progress for user {user_id}: {e}")
        raise HTTPException(status_code=500, detail="Failed to update progress")


@router.post("/skip")
async def skip_onboarding(
    user_id: str = Depends(get_current_user_id),
    db: Session = Depends(get_db)
):
    """
    Skip the onboarding process for the authenticated user.

    Marks onboarding as complete without going through steps.
    """
    try:
        manager = get_onboarding_manager()
        success = manager.skip_onboarding(user_id)

        if not success:
            raise HTTPException(status_code=500, detail="Failed to skip onboarding")

        # Audit the skip action
        audit_manager.log_request_response(
            operation="onboarding.skip",
            action="update",
            request=None,
            response={"status": "skipped"},
            resource_type="onboarding",
            resource_id=user_id
        )

        return {"message": "Onboarding skipped successfully"}

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Failed to skip onboarding for user {user_id}: {e}")
        raise HTTPException(status_code=500, detail="Failed to skip onboarding")


@router.post("/reset")
async def reset_onboarding(
    user_id: str = Depends(get_current_user_id),
    db: Session = Depends(get_db)
):
    """
    Reset onboarding progress for the authenticated user.

    Allows users to restart the onboarding process from the beginning.
    """
    try:
        manager = get_onboarding_manager()
        result = manager.reset_onboarding(user_id)

        # Audit the reset
        audit_manager.log_request_response(
            operation="onboarding.reset",
            action="update",
            request=None,
            response={"status": "reset"},
            resource_type="onboarding",
            resource_id=user_id
        )

        return result

    except Exception as e:
        logger.error(f"Failed to reset onboarding for user {user_id}: {e}")
        raise HTTPException(status_code=500, detail="Failed to reset onboarding")


# Tutorial endpoints
@router.get("/tutorials")
async def get_available_tutorials(
    tutorial_type: Optional[TutorialType] = Query(None, description="Filter by tutorial type"),
    difficulty: Optional[str] = Query(None, description="Filter by difficulty level"),
    user_id: str = Depends(get_current_user_id),
    db: Session = Depends(get_db)
):
    """
    Get all available tutorials, optionally filtered.

    Returns tutorials with user progress information if available.
    """
    try:
        manager = get_tutorial_manager()
        tutorials = manager.get_available_tutorials(user_id)

        # Apply filters
        if tutorial_type:
            tutorials = [t for t in tutorials if t.get("type") == tutorial_type]

        if difficulty:
            tutorials = [t for t in tutorials if t.get("difficulty") == difficulty]

        # Add recommendations
        recommendations = get_recommended_tutorials(user_id)
        recommended_ids = {t["tutorial_id"] for t in recommendations}

        for tutorial in tutorials:
            tutorial["is_recommended"] = tutorial["tutorial_id"] in recommended_ids

        return {"tutorials": tutorials, "total": len(tutorials)}

    except Exception as e:
        logger.error(f"Failed to get tutorials for user {user_id}: {e}")
        raise HTTPException(status_code=500, detail="Failed to retrieve tutorials")


@router.get("/tutorials/recommended")
async def get_recommended_tutorials_endpoint(
    user_id: str = Depends(get_current_user_id),
    db: Session = Depends(get_db)
):
    """
    Get tutorials recommended for the authenticated user.

    Recommendations are based on user onboarding status and experience level.
    """
    try:
        recommendations = get_recommended_tutorials(user_id)
        return {"recommendations": recommendations, "total": len(recommendations)}

    except Exception as e:
        logger.error(f"Failed to get tutorial recommendations for user {user_id}: {e}")
        raise HTTPException(status_code=500, detail="Failed to get recommendations")


@router.get("/tutorials/{tutorial_id}")
async def get_tutorial(
    tutorial_id: str,
    user_id: str = Depends(get_current_user_id),
    db: Session = Depends(get_db)
):
    """
    Get a specific tutorial by ID.

    Includes user progress information if available.
    """
    try:
        manager = get_tutorial_manager()
        tutorial = manager.get_tutorial(tutorial_id)

        if not tutorial:
            raise HTTPException(status_code=404, detail="Tutorial not found")

        # Add user progress
        progress = manager.get_tutorial_progress(user_id, tutorial_id)
        if progress:
            tutorial["progress"] = progress

        return tutorial

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Failed to get tutorial {tutorial_id} for user {user_id}: {e}")
        raise HTTPException(status_code=500, detail="Failed to retrieve tutorial")


@router.post("/tutorials/{tutorial_id}/start")
async def start_tutorial(
    tutorial_id: str,
    user_id: str = Depends(get_current_user_id),
    db: Session = Depends(get_db)
):
    """
    Start a tutorial for the authenticated user.

    Initializes progress tracking for the tutorial.
    """
    try:
        manager = get_tutorial_manager()
        result = manager.start_tutorial(user_id, tutorial_id)

        # Audit tutorial start
        audit_manager.log_request_response(
            operation="tutorial.start",
            action="create",
            request={"tutorial_id": tutorial_id},
            response={"status": "started"},
            resource_type="tutorial",
            resource_id=f"{user_id}:{tutorial_id}"
        )

        return result

    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except Exception as e:
        logger.error(f"Failed to start tutorial {tutorial_id} for user {user_id}: {e}")
        raise HTTPException(status_code=500, detail="Failed to start tutorial")


@router.get("/tutorials/{tutorial_id}/step/{step_id}")
async def get_tutorial_step(
    tutorial_id: str,
    step_id: str,
    user_id: str = Depends(get_current_user_id),
    db: Session = Depends(get_db)
):
    """
    Get a specific step from a tutorial.

    Includes user progress for that step.
    """
    try:
        manager = get_tutorial_manager()
        step = manager.get_tutorial_step(tutorial_id, step_id)

        if not step:
            raise HTTPException(status_code=404, detail="Tutorial step not found")

        # Add user progress for this step
        progress = manager.get_tutorial_progress(user_id, tutorial_id)
        if progress:
            step_completed = step_id in progress.get("completed_steps", [])
            step["is_completed"] = step_completed
            step["is_current"] = step_id == progress.get("current_step")

        return step

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Failed to get tutorial step {tutorial_id}:{step_id} for user {user_id}: {e}")
        raise HTTPException(status_code=500, detail="Failed to retrieve tutorial step")


@router.post("/tutorials/{tutorial_id}/progress")
async def update_tutorial_progress(
    tutorial_id: str,
    step_id: str,
    completed: bool = False,
    user_id: str = Depends(get_current_user_id),
    db: Session = Depends(get_db)
):
    """
    Update progress for a tutorial step.

    Args:
        tutorial_id: ID of the tutorial
        step_id: ID of the step being updated
        completed: Whether the step is being marked as completed
    """
    try:
        manager = get_tutorial_manager()
        result = manager.update_tutorial_progress(user_id, tutorial_id, step_id, completed)

        # Audit progress update
        audit_manager.log_request_response(
            operation="tutorial.progress.update",
            action="update",
            request={"tutorial_id": tutorial_id, "step_id": step_id, "completed": completed},
            response={"status": "updated"},
            resource_type="tutorial",
            resource_id=f"{user_id}:{tutorial_id}:{step_id}"
        )

        return result

    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except Exception as e:
        logger.error(f"Failed to update tutorial progress for user {user_id}: {e}")
        raise HTTPException(status_code=500, detail="Failed to update progress")


@router.get("/tutorials/{tutorial_id}/progress")
async def get_tutorial_progress(
    tutorial_id: str,
    user_id: str = Depends(get_current_user_id),
    db: Session = Depends(get_db)
):
    """
    Get user progress for a specific tutorial.
    """
    try:
        manager = get_tutorial_manager()
        progress = manager.get_tutorial_progress(user_id, tutorial_id)

        if not progress:
            raise HTTPException(status_code=404, detail="Tutorial progress not found")

        return progress

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Failed to get tutorial progress for user {user_id}: {e}")
        raise HTTPException(status_code=500, detail="Failed to retrieve progress")


@router.get("/analytics/overview")
async def get_onboarding_analytics(
    days: int = Query(30, description="Number of days to analyze"),
    user_id: str = Depends(get_current_user_id),
    db: Session = Depends(get_db)
):
    """
    Get analytics overview for onboarding and tutorials.

    Includes completion rates, time spent, and engagement metrics.
    """
    try:
        # Get onboarding completion rate
        onboarding_status = check_onboarding_completion(user_id)
        onboarding_complete = onboarding_status.get("is_complete", False)

        # Get tutorial statistics
        manager = get_tutorial_manager()
        tutorials = manager.get_available_tutorials(user_id)
        completed_tutorials = sum(1 for t in tutorials if t.get("progress", {}).get("is_completed", False))

        # Calculate engagement score (simplified)
        engagement_score = 0
        if onboarding_complete:
            engagement_score += 50
        engagement_score += min(completed_tutorials * 10, 50)  # Max 50 points for tutorials

        return {
            "user_id": user_id,
            "onboarding_completed": onboarding_complete,
            "onboarding_progress": onboarding_status.get("progress_percentage", 0),
            "tutorials_completed": completed_tutorials,
            "tutorials_total": len(tutorials),
            "engagement_score": engagement_score,
            "analysis_period_days": days
        }

    except Exception as e:
        logger.error(f"Failed to get onboarding analytics for user {user_id}: {e}")
        raise HTTPException(status_code=500, detail="Failed to retrieve analytics")


@router.get("/checklist")
async def get_user_checklist(
    user_id: str = Depends(get_current_user_id),
    db: Session = Depends(get_db)
):
    """
    Get a personalized checklist of next steps for the user.

    Combines onboarding steps, tutorial recommendations, and feature suggestions.
    """
    try:
        onboarding_status = check_onboarding_completion(user_id)
        recommendations = get_recommended_tutorials(user_id)

        checklist = []

        # Add onboarding items if not complete
        if not onboarding_status.get("is_complete", False):
            current_step = onboarding_status.get("current_step")
            next_step = onboarding_status.get("next_step")

            if next_step:
                step_info = onboarding_status.get("steps", {}).get(next_step, {})
                checklist.append({
                    "id": f"onboarding_{next_step}",
                    "type": "onboarding",
                    "title": step_info.get("title", next_step),
                    "description": step_info.get("description", ""),
                    "priority": "high",
                    "estimated_time": step_info.get("estimated_time", 5),
                    "action_url": f"/onboarding/step/{next_step}"
                })

        # Add tutorial recommendations
        for tutorial in recommendations[:3]:  # Limit to top 3
            checklist.append({
                "id": f"tutorial_{tutorial['tutorial_id']}",
                "type": "tutorial",
                "title": f"Try: {tutorial['title']}",
                "description": tutorial['description'],
                "priority": "medium",
                "estimated_time": tutorial['estimated_time'],
                "action_url": f"/tutorials/{tutorial['tutorial_id']}"
            })

        # Add feature exploration items for experienced users
        if onboarding_status.get("is_complete", False):
            checklist.extend([
                {
                    "id": "explore_advanced_queries",
                    "type": "feature",
                    "title": "Explore Advanced Query Features",
                    "description": "Try multi-repository queries and advanced search patterns",
                    "priority": "low",
                    "estimated_time": 10,
                    "action_url": "/query"
                },
                {
                    "id": "share_insights",
                    "type": "feature",
                    "title": "Share Your Insights",
                    "description": "Learn how to share findings with your team",
                    "priority": "low",
                    "estimated_time": 5,
                    "action_url": "/insights"
                }
            ])

        return {
            "checklist": checklist,
            "total_items": len(checklist),
            "completed_today": 0  # Would track daily completions
        }

    except Exception as e:
        logger.error(f"Failed to get user checklist for {user_id}: {e}")
        raise HTTPException(status_code=500, detail="Failed to retrieve checklist")
