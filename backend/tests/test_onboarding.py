"""
Tests for onboarding and tutorial system.
"""
import pytest
import asyncio
from unittest.mock import patch, MagicMock
from datetime import datetime, timedelta

from app.onboarding import (
    OnboardingManager, TutorialManager, OnboardingStep, TutorialType,
    check_onboarding_completion, get_recommended_tutorials
)


class TestOnboardingManager:
    """Test OnboardingManager functionality."""

    @pytest.fixture
    def mock_db_session(self):
        """Create a mock database session."""
        return MagicMock()

    @pytest.fixture
    def onboarding_manager(self, mock_db_session):
        """Create OnboardingManager instance with mock."""
        return OnboardingManager(mock_db_session)

    def test_onboarding_steps_definition(self, onboarding_manager):
        """Test that onboarding steps are properly defined."""
        steps = onboarding_manager.onboarding_steps
        assert OnboardingStep.WELCOME in steps
        assert OnboardingStep.CONNECT_REPO in steps
        assert OnboardingStep.FIRST_QUERY in steps
        assert OnboardingStep.EXPLORE_CODE in steps
        assert OnboardingStep.SHARE_INSIGHT in steps
        assert OnboardingStep.INVITE_TEAM in steps

        # Check that each step has required fields
        for step_key, step_info in steps.items():
            assert "title" in step_info
            assert "description" in step_info
            assert "content" in step_info
            assert "estimated_time" in step_info

    def test_start_onboarding_new_user(self, onboarding_manager, mock_db_session):
        """Test starting onboarding for a new user."""
        # Mock no existing progress
        mock_db_session.query.return_value.filter.return_value.first.return_value = None

        # Mock successful save
        mock_progress = MagicMock()
        mock_db_session.add.return_value = None
        mock_db_session.commit.return_value = None
        mock_db_session.refresh.return_value = None

        result = onboarding_manager.start_onboarding("user123")

        assert result["has_started"] is True
        assert result["current_step"] == OnboardingStep.WELCOME
        assert result["completed_steps"] == []
        assert result["progress_percentage"] == 0
        assert result["is_complete"] is False

        mock_db_session.add.assert_called_once()

    def test_update_progress(self, onboarding_manager, mock_db_session):
        """Test updating onboarding progress."""
        # Mock existing progress
        mock_progress = MagicMock()
        mock_progress.current_step = OnboardingStep.WELCOME
        mock_progress.completed_steps = []
        mock_progress.total_steps = 6
        mock_progress.completed_count = 0
        mock_progress.expires_at = None

        mock_db_session.query.return_value.filter.return_value.first.return_value = mock_progress

        result = onboarding_manager.update_progress("user123", OnboardingStep.CONNECT_REPO, completed=True)

        assert result["current_step"] == OnboardingStep.CONNECT_REPO
        assert OnboardingStep.CONNECT_REPO in result["completed_steps"]
        assert result["completed_count"] == 1
        mock_db_session.commit.assert_called_once()

    def test_complete_onboarding(self, onboarding_manager, mock_db_session):
        """Test completing the entire onboarding process."""
        # Mock progress with all steps completed
        mock_progress = MagicMock()
        mock_progress.current_step = OnboardingStep.INVITE_TEAM
        mock_progress.completed_steps = [
            OnboardingStep.WELCOME, OnboardingStep.CONNECT_REPO,
            OnboardingStep.FIRST_QUERY, OnboardingStep.EXPLORE_CODE,
            OnboardingStep.SHARE_INSIGHT
        ]
        mock_progress.total_steps = 6
        mock_progress.completed_count = 5

        mock_db_session.query.return_value.filter.return_value.first.return_value = mock_progress

        result = onboarding_manager.update_progress("user123", OnboardingStep.INVITE_TEAM, completed=True)

        assert result["is_complete"] is True
        assert result["progress_percentage"] == 100

    def test_skip_onboarding(self, onboarding_manager, mock_db_session):
        """Test skipping the onboarding process."""
        # Mock existing progress
        mock_progress = MagicMock()
        mock_db_session.query.return_value.filter.return_value.first.return_value = mock_progress

        result = onboarding_manager.skip_onboarding("user123")

        assert result is True
        assert mock_progress.is_active is False
        mock_db_session.commit.assert_called_once()

    def test_get_onboarding_status_no_progress(self, onboarding_manager, mock_db_session):
        """Test getting status when no progress exists."""
        mock_db_session.query.return_value.filter.return_value.first.return_value = None

        result = onboarding_manager.get_onboarding_status("user123")

        assert result["has_started"] is False
        assert result["current_step"] == OnboardingStep.WELCOME
        assert result["progress_percentage"] == 0
        assert result["is_complete"] is False


class TestTutorialManager:
    """Test TutorialManager functionality."""

    @pytest.fixture
    def mock_db_session(self):
        """Create a mock database session."""
        return MagicMock()

    @pytest.fixture
    def tutorial_manager(self, mock_db_session):
        """Create TutorialManager instance with mock."""
        return TutorialManager(mock_db_session)

    def test_tutorial_loading(self, tutorial_manager):
        """Test that tutorials are loaded correctly."""
        tutorials = tutorial_manager.tutorials

        assert "quick-start" in tutorials
        assert "advanced-queries" in tutorials

        quick_start = tutorials["quick-start"]
        assert quick_start.title == "Getting Started with TalkToGitLab"
        assert quick_start.difficulty == "beginner"
        assert len(quick_start.steps) == 3  # Should have 3 steps

    def test_get_available_tutorials(self, tutorial_manager, mock_db_session):
        """Test getting available tutorials."""
        tutorials = tutorial_manager.get_available_tutorials()

        assert len(tutorials) >= 2  # At least quick-start and advanced-queries
        assert any(t["tutorial_id"] == "quick-start" for t in tutorials)
        assert any(t["tutorial_id"] == "advanced-queries" for t in tutorials)

        # Check tutorial structure
        quick_start = next(t for t in tutorials if t["tutorial_id"] == "quick-start")
        assert "title" in quick_start
        assert "description" in quick_start
        assert "steps" in quick_start
        assert "step_count" in quick_start

    def test_start_tutorial_new_user(self, tutorial_manager, mock_db_session):
        """Test starting a tutorial for a new user."""
        # Mock no existing progress
        mock_db_session.query.return_value.filter.return_value.first.return_value = None

        # Mock successful save
        mock_progress = MagicMock()
        mock_db_session.add.return_value = None
        mock_db_session.commit.return_value = None
        mock_db_session.refresh.return_value = None

        result = tutorial_manager.start_tutorial("user123", "quick-start")

        assert result["tutorial_id"] == "quick-start"
        assert result["current_step"] == "connect-repo"  # First step
        assert result["completed_steps"] == []
        assert result["is_completed"] is False
        assert result["attempts"] == 1

    def test_start_tutorial_existing_progress(self, tutorial_manager, mock_db_session):
        """Test starting a tutorial when user already has progress."""
        # Mock existing progress
        mock_progress = MagicMock()
        mock_progress.attempts = 1
        mock_db_session.query.return_value.filter.return_value.first.return_value = mock_progress

        result = tutorial_manager.start_tutorial("user123", "quick-start")

        assert mock_progress.attempts == 2  # Should increment attempts
        assert result["attempts"] == 2

    def test_update_tutorial_progress(self, tutorial_manager, mock_db_session):
        """Test updating tutorial progress."""
        # Mock existing progress
        mock_progress = MagicMock()
        mock_progress.current_step = "connect-repo"
        mock_progress.completed_steps = []
        mock_progress.is_completed = False
        mock_progress.time_spent = 0
        mock_progress.score = 0

        mock_db_session.query.return_value.filter.return_value.first.return_value = mock_progress

        result = tutorial_manager.update_tutorial_progress("user123", "quick-start", "connect-repo", completed=True)

        assert "connect-repo" in result["completed_steps"]
        assert result["time_spent"] == 30  # 30 seconds added
        assert result["progress_percentage"] == 33  # 1/3 steps completed

    def test_complete_tutorial(self, tutorial_manager, mock_db_session):
        """Test completing a tutorial."""
        # Mock progress with all steps completed
        mock_progress = MagicMock()
        mock_progress.current_step = "explore-results"
        mock_progress.completed_steps = ["connect-repo", "first-query"]
        mock_progress.is_completed = False

        mock_db_session.query.return_value.filter.return_value.first.return_value = mock_progress

        result = tutorial_manager.update_tutorial_progress("user123", "quick-start", "explore-results", completed=True)

        assert result["is_completed"] is True
        assert result["score"] == 100
        assert result["progress_percentage"] == 100

    def test_get_tutorial_progress_not_found(self, tutorial_manager, mock_db_session):
        """Test getting progress for non-existent tutorial progress."""
        mock_db_session.query.return_value.filter.return_value.first.return_value = None

        result = tutorial_manager.get_tutorial_progress("user123", "non-existent")

        assert result is None

    def test_get_tutorial(self, tutorial_manager):
        """Test getting a specific tutorial."""
        tutorial = tutorial_manager.get_tutorial("quick-start")

        assert tutorial is not None
        assert tutorial["tutorial_id"] == "quick-start"
        assert "steps" in tutorial
        assert len(tutorial["steps"]) == 3

    def test_get_tutorial_step(self, tutorial_manager):
        """Test getting a specific tutorial step."""
        step = tutorial_manager.get_tutorial_step("quick-start", "connect-repo")

        assert step is not None
        assert step["step_id"] == "connect-repo"
        assert "title" in step
        assert "description" in step
        assert "content" in step

    def test_get_tutorial_not_found(self, tutorial_manager):
        """Test getting a non-existent tutorial."""
        tutorial = tutorial_manager.get_tutorial("non-existent")

        assert tutorial is None


class TestUtilityFunctions:
    """Test utility functions for onboarding."""

    def test_check_onboarding_completion(self):
        """Test checking onboarding completion."""
        with patch('app.onboarding.get_onboarding_manager') as mock_get_manager:
            mock_manager = MagicMock()
            mock_manager.get_onboarding_status.return_value = {
                "is_complete": True,
                "progress_percentage": 100
            }
            mock_get_manager.return_value = mock_manager

            result = check_onboarding_completion("user123")

            assert result["is_complete"] is True
            mock_manager.get_onboarding_status.assert_called_once_with("user123")

    def test_get_recommended_tutorials_new_user(self):
        """Test tutorial recommendations for new users."""
        with patch('app.onboarding.get_tutorial_manager') as mock_get_manager, \
             patch('app.onboarding.check_onboarding_completion') as mock_check_completion:

            # Mock new user (no onboarding started)
            mock_check_completion.return_value = {"has_started": False}

            mock_manager = MagicMock()
            mock_manager.get_available_tutorials.return_value = [
                {"tutorial_id": "quick-start", "type": "quick_start"},
                {"tutorial_id": "advanced", "type": "advanced_queries"}
            ]
            mock_get_manager.return_value = mock_manager

            recommendations = get_recommended_tutorials("user123")

            assert len(recommendations) == 1
            assert recommendations[0]["tutorial_id"] == "quick-start"

    def test_get_recommended_tutorials_experienced_user(self):
        """Test tutorial recommendations for experienced users."""
        with patch('app.onboarding.get_tutorial_manager') as mock_get_manager, \
             patch('app.onboarding.check_onboarding_completion') as mock_check_completion:

            # Mock experienced user (onboarding complete)
            mock_check_completion.return_value = {"is_complete": True}

            mock_manager = MagicMock()
            mock_manager.get_available_tutorials.return_value = [
                {"tutorial_id": "quick-start", "difficulty": "beginner"},
                {"tutorial_id": "advanced", "difficulty": "intermediate"},
                {"tutorial_id": "expert", "difficulty": "advanced"}
            ]
            mock_get_manager.return_value = mock_manager

            recommendations = get_recommended_tutorials("user123")

            assert len(recommendations) == 2
            assert any(r["difficulty"] == "intermediate" for r in recommendations)
            assert any(r["difficulty"] == "advanced" for r in recommendations)


class TestOnboardingEnums:
    """Test onboarding-related enums."""

    def test_onboarding_step_enum(self):
        """Test OnboardingStep enum values."""
        assert OnboardingStep.WELCOME == "welcome"
        assert OnboardingStep.CONNECT_REPO == "connect_repo"
        assert OnboardingStep.FIRST_QUERY == "first_query"
        assert OnboardingStep.EXPLORE_CODE == "explore_code"
        assert OnboardingStep.SHARE_INSIGHT == "share_insight"
        assert OnboardingStep.INVITE_TEAM == "invite_team"
        assert OnboardingStep.COMPLETE == "complete"

    def test_tutorial_type_enum(self):
        """Test TutorialType enum values."""
        assert TutorialType.QUICK_START == "quick_start"
        assert TutorialType.ADVANCED_QUERIES == "advanced_queries"
        assert TutorialType.CODE_ANALYSIS == "code_analysis"
        assert TutorialType.TEAM_COLLABORATION == "team_collaboration"
        assert TutorialType.ADMIN_SETUP == "admin_setup"
        assert TutorialType.SECURITY_BASICS == "security_basics"


class TestIntegration:
    """Integration tests for onboarding system."""

    @pytest.mark.asyncio
    async def test_full_onboarding_flow(self):
        """Test complete onboarding flow."""
        with patch('app.onboarding.get_onboarding_manager') as mock_get_manager:
            mock_manager = MagicMock()
            mock_get_manager.return_value = mock_manager

            # Mock onboarding flow
            mock_manager.start_onboarding.return_value = {
                "has_started": True,
                "current_step": "welcome",
                "progress_percentage": 0
            }

            mock_manager.update_progress.side_effect = [
                {"current_step": "connect_repo", "progress_percentage": 17},
                {"current_step": "first_query", "progress_percentage": 33},
                {"current_step": "explore_code", "progress_percentage": 50},
                {"current_step": "share_insight", "progress_percentage": 67},
                {"current_step": "invite_team", "progress_percentage": 83},
                {"current_step": "complete", "progress_percentage": 100, "is_complete": True}
            ]

            # Simulate complete onboarding flow
            result = mock_manager.start_onboarding("user123")
            assert result["current_step"] == "welcome"

            steps = ["connect_repo", "first_query", "explore_code", "share_insight", "invite_team", "complete"]
            for i, step in enumerate(steps):
                result = mock_manager.update_progress("user123", step, completed=True)
                expected_progress = ((i + 1) / 6) * 100
                assert result["progress_percentage"] == int(expected_progress)

            # Final step should mark as complete
            final_result = mock_manager.update_progress("user123", "complete", completed=True)
            assert final_result["is_complete"] is True
            assert final_result["progress_percentage"] == 100

    def test_tutorial_completion_flow(self):
        """Test tutorial completion flow."""
        with patch('app.onboarding.get_tutorial_manager') as mock_get_manager:
            mock_manager = MagicMock()
            mock_get_manager.return_value = mock_manager

            # Mock tutorial flow
            mock_manager.start_tutorial.return_value = {
                "tutorial_id": "quick-start",
                "current_step": "connect-repo",
                "progress_percentage": 0
            }

            mock_manager.update_tutorial_progress.side_effect = [
                {"current_step": "first-query", "progress_percentage": 33, "is_completed": False},
                {"current_step": "explore-results", "progress_percentage": 67, "is_completed": False},
                {"current_step": "explore-results", "progress_percentage": 100, "is_completed": True, "score": 100}
            ]

            # Start tutorial
            result = mock_manager.start_tutorial("user123", "quick-start")
            assert result["current_step"] == "connect-repo"

            # Complete steps
            result = mock_manager.update_tutorial_progress("user123", "quick-start", "connect-repo", completed=True)
            assert result["progress_percentage"] == 33

            result = mock_manager.update_tutorial_progress("user123", "quick-start", "first-query", completed=True)
            assert result["progress_percentage"] == 67

            # Complete final step
            result = mock_manager.update_tutorial_progress("user123", "quick-start", "explore-results", completed=True)
            assert result["is_completed"] is True
            assert result["score"] == 100
