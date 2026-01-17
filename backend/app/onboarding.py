"""
User onboarding and tutorial system for TalkToGitLab.

This module provides interactive onboarding experiences and tutorials
to help users get started with the AI code intelligence platform.
"""

from typing import Dict, List, Any, Optional, Set
from datetime import datetime, timedelta
from enum import Enum
import json
import logging

from .database import Base, get_db
from .config import settings

logger = logging.getLogger(__name__)


class OnboardingStep(str, Enum):
    """Onboarding steps for new users."""
    WELCOME = "welcome"
    CONNECT_REPO = "connect_repo"
    FIRST_QUERY = "first_query"
    EXPLORE_CODE = "explore_code"
    SHARE_INSIGHT = "share_insight"
    INVITE_TEAM = "invite_team"
    COMPLETE = "complete"


class TutorialType(str, Enum):
    """Types of tutorials available."""
    QUICK_START = "quick_start"
    ADVANCED_QUERIES = "advanced_queries"
    CODE_ANALYSIS = "code_analysis"
    TEAM_COLLABORATION = "team_collaboration"
    ADMIN_SETUP = "admin_setup"
    SECURITY_BASICS = "security_basics"


class TutorialStep:
    """Represents a single step in a tutorial."""

    def __init__(self, step_id: str, title: str, description: str,
                 content: Dict[str, Any], prerequisites: List[str] = None,
                 estimated_time: int = 5):
        self.step_id = step_id
        self.title = title
        self.description = description
        self.content = content
        self.prerequisites = prerequisites or []
        self.estimated_time = estimated_time  # minutes

    def to_dict(self) -> Dict[str, Any]:
        return {
            "step_id": self.step_id,
            "title": self.title,
            "description": self.description,
            "content": self.content,
            "prerequisites": self.prerequisites,
            "estimated_time": self.estimated_time
        }


class Tutorial:
    """Represents a complete tutorial with multiple steps."""

    def __init__(self, tutorial_id: str, title: str, description: str,
                 tutorial_type: TutorialType, difficulty: str = "beginner",
                 estimated_time: int = 15, target_audience: List[str] = None):
        self.tutorial_id = tutorial_id
        self.title = title
        self.description = description
        self.tutorial_type = tutorial_type
        self.difficulty = difficulty
        self.estimated_time = estimated_time
        self.target_audience = target_audience or ["all"]
        self.steps: List[TutorialStep] = []

    def add_step(self, step: TutorialStep):
        """Add a step to the tutorial."""
        self.steps.append(step)

    def get_step(self, step_id: str) -> Optional[TutorialStep]:
        """Get a specific step by ID."""
        return next((step for step in self.steps if step.step_id == step_id), None)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "tutorial_id": self.tutorial_id,
            "title": self.title,
            "description": self.description,
            "type": self.tutorial_type,
            "difficulty": self.difficulty,
            "estimated_time": self.estimated_time,
            "target_audience": self.target_audience,
            "steps": [step.to_dict() for step in self.steps],
            "step_count": len(self.steps)
        }


class UserOnboardingProgress(Base):
    """Database model for tracking user onboarding progress."""
    __tablename__ = "user_onboarding_progress"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(String(255), nullable=False, index=True)
    current_step = Column(String(50), default=OnboardingStep.WELCOME)
    completed_steps = Column(JSON, default=list)  # List of completed step IDs
    started_at = Column(DateTime, default=lambda: datetime.utcnow())
    completed_at = Column(DateTime)
    is_active = Column(Boolean, default=True)

    # Progress tracking
    total_steps = Column(Integer, default=6)
    completed_count = Column(Integer, default=0)
    last_activity = Column(DateTime, default=lambda: datetime.utcnow())

    __table_args__ = (
        {'schema': None}
    )


class UserTutorialProgress(Base):
    """Database model for tracking user tutorial progress."""
    __tablename__ = "user_tutorial_progress"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(String(255), nullable=False, index=True)
    tutorial_id = Column(String(100), nullable=False)
    current_step = Column(String(100))
    completed_steps = Column(JSON, default=list)
    started_at = Column(DateTime, default=lambda: datetime.utcnow())
    completed_at = Column(DateTime)
    is_completed = Column(Boolean, default=False)

    # Progress metrics
    time_spent = Column(Integer, default=0)  # seconds
    attempts = Column(Integer, default=0)
    score = Column(Integer, default=0)  # percentage

    __table_args__ = (
        {'schema': None}
    )


class TutorialAnalytics(Base):
    """Database model for tutorial usage analytics."""
    __tablename__ = "tutorial_analytics"

    id = Column(Integer, primary_key=True, index=True)
    tutorial_id = Column(String(100), nullable=False, index=True)
    user_id = Column(String(255), nullable=False, index=True)
    action = Column(String(50), nullable=False)  # "start", "complete", "skip", "retry"
    step_id = Column(String(100))
    timestamp = Column(DateTime, default=lambda: datetime.utcnow())
    metadata = Column(JSON)  # Additional context

    __table_args__ = (
        {'schema': None}
    )


class OnboardingManager:
    """Manages user onboarding flow and progress."""

    def __init__(self, db_session):
        self.db = db_session
        self.onboarding_steps = self._get_onboarding_steps()

    def _get_onboarding_steps(self) -> Dict[str, Dict[str, Any]]:
        """Get the predefined onboarding steps."""
        return {
            OnboardingStep.WELCOME: {
                "title": "Welcome to TalkToGitLab",
                "description": "Get started with AI-powered code intelligence",
                "content": {
                    "type": "welcome",
                    "message": "Welcome! Let's get you set up with TalkToGitLab.",
                    "features": [
                        "Natural language code queries",
                        "Multi-repository support",
                        "AI-powered code analysis"
                    ]
                },
                "estimated_time": 2
            },
            OnboardingStep.CONNECT_REPO: {
                "title": "Connect Your First Repository",
                "description": "Link a GitHub or GitLab repository to start exploring",
                "content": {
                    "type": "action",
                    "action": "connect_repository",
                    "instructions": [
                        "Click 'Connect Repository' in the sidebar",
                        "Authorize TalkToGitLab to access your repositories",
                        "Select a repository to index",
                        "Wait for the indexing to complete"
                    ]
                },
                "estimated_time": 5
            },
            OnboardingStep.FIRST_QUERY: {
                "title": "Ask Your First Question",
                "description": "Experience the power of AI code queries",
                "content": {
                    "type": "interactive",
                    "action": "first_query",
                    "suggestions": [
                        "How does the authentication system work?",
                        "What are the main API endpoints?",
                        "How is error handling implemented?"
                    ]
                },
                "estimated_time": 3
            },
            OnboardingStep.EXPLORE_CODE: {
                "title": "Explore Code Insights",
                "description": "Discover advanced code analysis features",
                "content": {
                    "type": "exploration",
                    "features": [
                        "Code architecture overview",
                        "Dependency mapping",
                        "Entry point identification",
                        "Language and framework detection"
                    ]
                },
                "estimated_time": 5
            },
            OnboardingStep.SHARE_INSIGHT: {
                "title": "Share Your Insights",
                "description": "Learn how to share findings with your team",
                "content": {
                    "type": "collaboration",
                    "actions": [
                        "Save interesting queries",
                        "Share insights with team members",
                        "Export analysis results"
                    ]
                },
                "estimated_time": 3
            },
            OnboardingStep.INVITE_TEAM: {
                "title": "Invite Your Team",
                "description": "Bring your colleagues to boost productivity",
                "content": {
                    "type": "invitation",
                    "benefits": [
                        "Shared knowledge base",
                        "Collaborative problem solving",
                        "Team insights and analytics"
                    ]
                },
                "estimated_time": 2
            }
        }

    def start_onboarding(self, user_id: str) -> Dict[str, Any]:
        """Start the onboarding process for a user."""
        try:
            # Check if user already has onboarding progress
            progress = self.db.query(UserOnboardingProgress).filter(
                UserOnboardingProgress.user_id == user_id,
                UserOnboardingProgress.is_active == True
            ).first()

            if not progress:
                # Create new onboarding progress
                progress = UserOnboardingProgress(
                    user_id=user_id,
                    current_step=OnboardingStep.WELCOME,
                    completed_steps=[],
                    total_steps=len(self.onboarding_steps)
                )
                self.db.add(progress)
                self.db.commit()
                self.db.refresh(progress)

            return self.get_onboarding_status(user_id)

        except Exception as e:
            logger.error(f"Failed to start onboarding for user {user_id}: {e}")
            raise

    def update_progress(self, user_id: str, step: str, completed: bool = False) -> Dict[str, Any]:
        """Update user onboarding progress."""
        try:
            progress = self.db.query(UserOnboardingProgress).filter(
                UserOnboardingProgress.user_id == user_id,
                UserOnboardingProgress.is_active == True
            ).first()

            if not progress:
                return self.start_onboarding(user_id)

            # Update progress
            progress.current_step = step
            progress.last_activity = datetime.utcnow()

            if completed and step not in progress.completed_steps:
                progress.completed_steps.append(step)
                progress.completed_count = len(progress.completed_steps)

            # Check if onboarding is complete
            if step == OnboardingStep.COMPLETE or progress.completed_count >= progress.total_steps:
                progress.completed_at = datetime.utcnow()
                progress.is_active = False

            self.db.commit()
            return self.get_onboarding_status(user_id)

        except Exception as e:
            logger.error(f"Failed to update onboarding progress for user {user_id}: {e}")
            raise

    def get_onboarding_status(self, user_id: str) -> Dict[str, Any]:
        """Get the current onboarding status for a user."""
        try:
            progress = self.db.query(UserOnboardingProgress).filter(
                UserOnboardingProgress.user_id == user_id,
                UserOnboardingProgress.is_active == True
            ).first()

            if not progress:
                return {
                    "has_started": False,
                    "current_step": OnboardingStep.WELCOME,
                    "completed_steps": [],
                    "progress_percentage": 0,
                    "is_complete": False
                }

            completed_set = set(progress.completed_steps)
            total_steps = progress.total_steps

            # Get next step
            next_step = None
            for step_key in self.onboarding_steps.keys():
                if step_key not in completed_set:
                    next_step = step_key
                    break

            return {
                "has_started": True,
                "current_step": progress.current_step,
                "next_step": next_step,
                "completed_steps": progress.completed_steps,
                "progress_percentage": int((progress.completed_count / total_steps) * 100),
                "is_complete": progress.completed_at is not None,
                "started_at": progress.started_at.isoformat() if progress.started_at else None,
                "completed_at": progress.completed_at.isoformat() if progress.completed_at else None,
                "steps": self.onboarding_steps
            }

        except Exception as e:
            logger.error(f"Failed to get onboarding status for user {user_id}: {e}")
            return {"has_started": False, "error": str(e)}

    def skip_onboarding(self, user_id: str) -> bool:
        """Skip the onboarding process for a user."""
        try:
            progress = self.db.query(UserOnboardingProgress).filter(
                UserOnboardingProgress.user_id == user_id,
                UserOnboardingProgress.is_active == True
            ).first()

            if progress:
                progress.is_active = False
                progress.completed_at = datetime.utcnow()
                self.db.commit()

            return True

        except Exception as e:
            logger.error(f"Failed to skip onboarding for user {user_id}: {e}")
            return False

    def reset_onboarding(self, user_id: str) -> Dict[str, Any]:
        """Reset onboarding progress for a user."""
        try:
            # Mark existing progress as inactive
            self.db.query(UserOnboardingProgress).filter(
                UserOnboardingProgress.user_id == user_id
            ).update({"is_active": False})

            # Start new onboarding
            return self.start_onboarding(user_id)

        except Exception as e:
            logger.error(f"Failed to reset onboarding for user {user_id}: {e}")
            raise


class TutorialManager:
    """Manages tutorials and user tutorial progress."""

    def __init__(self, db_session):
        self.db = db_session
        self.tutorials = self._load_tutorials()

    def _load_tutorials(self) -> Dict[str, Tutorial]:
        """Load predefined tutorials."""
        tutorials = {}

        # Quick Start Tutorial
        quick_start = Tutorial(
            "quick-start",
            "Getting Started with TalkToGitLab",
            "Learn the basics of using TalkToGitLab for code intelligence",
            TutorialType.QUICK_START,
            difficulty="beginner",
            estimated_time=15,
            target_audience=["developers", "new_users"]
        )

        quick_start.add_step(TutorialStep(
            "connect-repo",
            "Connect Your Repository",
            "Link your first repository to start exploring code",
            {
                "type": "action",
                "target": "sidebar.connect_repo",
                "instructions": [
                    "Navigate to the sidebar",
                    "Click 'Connect Repository'",
                    "Choose GitHub or GitLab",
                    "Select a repository and authorize access"
                ]
            },
            estimated_time=3
        ))

        quick_start.add_step(TutorialStep(
            "first-query",
            "Ask Your First Question",
            "Experience AI-powered code queries",
            {
                "type": "interactive",
                "target": "query_input",
                "examples": [
                    "How does authentication work?",
                    "What are the main API endpoints?",
                    "Show me the error handling patterns"
                ]
            },
            estimated_time=5
        ))

        quick_start.add_step(TutorialStep(
            "explore-results",
            "Explore Query Results",
            "Learn to navigate and understand AI responses",
            {
                "type": "exploration",
                "features": [
                    "Source code citations",
                    "Confidence scores",
                    "Related file suggestions",
                    "Follow-up questions"
                ]
            },
            estimated_time=4
        ))

        tutorials[quick_start.tutorial_id] = quick_start

        # Advanced Queries Tutorial
        advanced_queries = Tutorial(
            "advanced-queries",
            "Advanced Query Techniques",
            "Master sophisticated querying patterns and techniques",
            TutorialType.ADVANCED_QUERIES,
            difficulty="intermediate",
            estimated_time=25,
            target_audience=["developers", "analysts"]
        )

        advanced_queries.add_step(TutorialStep(
            "multi-repo-queries",
            "Multi-Repository Queries",
            "Query across multiple repositories simultaneously",
            {
                "type": "demonstration",
                "query_examples": [
                    "Compare authentication patterns across services",
                    "Find shared utilities in microservices",
                    "Analyze cross-service dependencies"
                ]
            },
            estimated_time=8
        ))

        tutorials[advanced_queries.tutorial_id] = advanced_queries

        return tutorials

    def get_available_tutorials(self, user_id: str = None) -> List[Dict[str, Any]]:
        """Get tutorials available to a user."""
        tutorials_list = []
        for tutorial in self.tutorials.values():
            tutorial_dict = tutorial.to_dict()

            # Add user progress if user_id provided
            if user_id:
                progress = self.get_tutorial_progress(user_id, tutorial.tutorial_id)
                if progress:
                    tutorial_dict["progress"] = progress

            tutorials_list.append(tutorial_dict)

        return tutorials_list

    def start_tutorial(self, user_id: str, tutorial_id: str) -> Dict[str, Any]:
        """Start a tutorial for a user."""
        try:
            if tutorial_id not in self.tutorials:
                raise ValueError(f"Tutorial {tutorial_id} not found")

            # Check if user already has progress
            progress = self.db.query(UserTutorialProgress).filter(
                UserTutorialProgress.user_id == user_id,
                UserTutorialProgress.tutorial_id == tutorial_id
            ).first()

            if not progress:
                # Create new progress
                progress = UserTutorialProgress(
                    user_id=user_id,
                    tutorial_id=tutorial_id,
                    current_step=self.tutorials[tutorial_id].steps[0].step_id if self.tutorials[tutorial_id].steps else None,
                    completed_steps=[],
                    attempts=1
                )
                self.db.add(progress)
            else:
                # Update existing progress
                progress.attempts += 1
                progress.started_at = datetime.utcnow()

            self.db.commit()
            self.db.refresh(progress)

            # Log analytics
            self._log_tutorial_analytics(user_id, tutorial_id, "start")

            return self.get_tutorial_progress(user_id, tutorial_id)

        except Exception as e:
            logger.error(f"Failed to start tutorial {tutorial_id} for user {user_id}: {e}")
            raise

    def update_tutorial_progress(self, user_id: str, tutorial_id: str,
                               step_id: str, completed: bool = False) -> Dict[str, Any]:
        """Update user progress in a tutorial."""
        try:
            progress = self.db.query(UserTutorialProgress).filter(
                UserTutorialProgress.user_id == user_id,
                UserTutorialProgress.tutorial_id == tutorial_id
            ).first()

            if not progress:
                raise ValueError(f"No progress found for tutorial {tutorial_id}")

            progress.current_step = step_id
            progress.time_spent += 30  # Assume 30 seconds per update

            if completed and step_id not in progress.completed_steps:
                progress.completed_steps.append(step_id)

                # Check if tutorial is complete
                tutorial = self.tutorials.get(tutorial_id)
                if tutorial and len(progress.completed_steps) >= len(tutorial.steps):
                    progress.is_completed = True
                    progress.completed_at = datetime.utcnow()
                    progress.score = 100

                    # Log completion analytics
                    self._log_tutorial_analytics(user_id, tutorial_id, "complete")

            self.db.commit()
            return self.get_tutorial_progress(user_id, tutorial_id)

        except Exception as e:
            logger.error(f"Failed to update tutorial progress: {e}")
            raise

    def get_tutorial_progress(self, user_id: str, tutorial_id: str) -> Optional[Dict[str, Any]]:
        """Get user progress for a specific tutorial."""
        try:
            progress = self.db.query(UserTutorialProgress).filter(
                UserTutorialProgress.user_id == user_id,
                UserTutorialProgress.tutorial_id == tutorial_id
            ).first()

            if not progress:
                return None

            tutorial = self.tutorials.get(tutorial_id)
            total_steps = len(tutorial.steps) if tutorial else 0

            return {
                "tutorial_id": progress.tutorial_id,
                "current_step": progress.current_step,
                "completed_steps": progress.completed_steps,
                "is_completed": progress.is_completed,
                "progress_percentage": int((len(progress.completed_steps) / total_steps) * 100) if total_steps > 0 else 0,
                "time_spent": progress.time_spent,
                "attempts": progress.attempts,
                "score": progress.score,
                "started_at": progress.started_at.isoformat() if progress.started_at else None,
                "completed_at": progress.completed_at.isoformat() if progress.completed_at else None
            }

        except Exception as e:
            logger.error(f"Failed to get tutorial progress: {e}")
            return None

    def get_tutorial(self, tutorial_id: str) -> Optional[Dict[str, Any]]:
        """Get a specific tutorial by ID."""
        tutorial = self.tutorials.get(tutorial_id)
        return tutorial.to_dict() if tutorial else None

    def get_tutorial_step(self, tutorial_id: str, step_id: str) -> Optional[Dict[str, Any]]:
        """Get a specific step from a tutorial."""
        tutorial = self.tutorials.get(tutorial_id)
        if tutorial:
            step = tutorial.get_step(step_id)
            return step.to_dict() if step else None
        return None

    def _log_tutorial_analytics(self, user_id: str, tutorial_id: str, action: str,
                              step_id: str = None, metadata: Dict[str, Any] = None):
        """Log tutorial analytics events."""
        try:
            analytics = TutorialAnalytics(
                tutorial_id=tutorial_id,
                user_id=user_id,
                action=action,
                step_id=step_id,
                metadata=metadata or {}
            )
            self.db.add(analytics)
            self.db.commit()

        except Exception as e:
            logger.error(f"Failed to log tutorial analytics: {e}")


# Global instances
_onboarding_manager = None
_tutorial_manager = None


def get_onboarding_manager():
    """Get global onboarding manager instance."""
    global _onboarding_manager
    if _onboarding_manager is None:
        db = next(get_db())
        _onboarding_manager = OnboardingManager(db)
    return _onboarding_manager


def get_tutorial_manager():
    """Get global tutorial manager instance."""
    global _tutorial_manager
    if _tutorial_manager is None:
        db = next(get_db())
        _tutorial_manager = TutorialManager(db)
    return _tutorial_manager


# Utility functions
def check_onboarding_completion(user_id: str) -> Dict[str, Any]:
    """Check if user has completed onboarding."""
    manager = get_onboarding_manager()
    return manager.get_onboarding_status(user_id)


def get_recommended_tutorials(user_id: str) -> List[Dict[str, Any]]:
    """Get tutorials recommended for a user based on their progress."""
    manager = get_tutorial_manager()
    onboarding_status = check_onboarding_completion(user_id)

    # Recommend quick start for new users
    if not onboarding_status.get("has_started", False):
        return [t for t in manager.get_available_tutorials(user_id)
               if t["type"] == TutorialType.QUICK_START]

    # Recommend based on onboarding progress
    if not onboarding_status.get("is_complete", False):
        return [t for t in manager.get_available_tutorials(user_id)
               if t["difficulty"] == "beginner"]

    # For experienced users, recommend advanced tutorials
    return [t for t in manager.get_available_tutorials(user_id)
           if t["difficulty"] in ["intermediate", "advanced"]]


# Import here to avoid circular import
from sqlalchemy import Column, Integer, String, Text, DateTime, Boolean, JSON, ForeignKey
from sqlalchemy.orm import relationship
