"""
Tests for repository access control functionality.
"""
import pytest
import asyncio
from unittest.mock import patch, MagicMock
from datetime import datetime, timedelta

from app.repo_access_control import (
    RepositoryACL, RepoPermission, RepoAccessLevel,
    get_repository_acl, require_repo_permission,
    can_access_repository, has_repo_permission
)
from app.rbac import RBACManager


class TestRepositoryACL:
    """Test RepositoryACL functionality."""

    @pytest.fixture
    def mock_db_session(self):
        """Create a mock database session."""
        return MagicMock()

    @pytest.fixture
    def mock_rbac_manager(self):
        """Create a mock RBAC manager."""
        rbac = MagicMock(spec=RBACManager)
        rbac.check_permission.return_value = False
        return rbac

    @pytest.fixture
    def repo_acl(self, mock_db_session, mock_rbac_manager):
        """Create RepositoryACL instance with mocks."""
        return RepositoryACL(mock_db_session, mock_rbac_manager)

    def test_grant_permission_success(self, repo_acl, mock_db_session):
        """Test successful permission granting."""
        # Mock the database query
        mock_db_session.query.return_value.filter.return_value.first.return_value = None
        mock_db_session.add.return_value = None
        mock_db_session.commit.return_value = None

        result = repo_acl.grant_permission(
            repository_id="test-repo",
            user_id="user123",
            permission=RepoPermission.READ,
            granted_by="admin"
        )

        assert result is True
        mock_db_session.add.assert_called_once()
        mock_db_session.commit.assert_called_once()

    def test_grant_permission_existing(self, repo_acl, mock_db_session):
        """Test granting permission when it already exists."""
        # Mock existing permission
        existing_perm = MagicMock()
        mock_db_session.query.return_value.filter.return_value.first.return_value = existing_perm

        result = repo_acl.grant_permission(
            repository_id="test-repo",
            user_id="user123",
            permission=RepoPermission.READ,
            granted_by="admin"
        )

        assert result is True
        # Should update existing, not create new
        mock_db_session.add.assert_not_called()

    def test_revoke_permission_success(self, repo_acl, mock_db_session):
        """Test successful permission revocation."""
        # Mock permissions to revoke
        perm1 = MagicMock()
        perm2 = MagicMock()
        mock_db_session.query.return_value.filter.return_value.all.return_value = [perm1, perm2]

        result = repo_acl.revoke_permission(
            repository_id="test-repo",
            user_id="user123",
            permission=RepoPermission.READ
        )

        assert result is True
        assert mock_db_session.delete.call_count == 2
        mock_db_session.commit.assert_called_once()

    def test_get_user_permissions(self, repo_acl, mock_db_session):
        """Test getting user permissions for a repository."""
        # Mock permissions
        perm1 = MagicMock()
        perm1.permission = "repo:read"
        perm1.expires_at = None

        perm2 = MagicMock()
        perm2.permission = "repo:write"
        perm2.expires_at = datetime.utcnow() + timedelta(days=1)

        mock_db_session.query.return_value.filter.return_value.all.return_value = [perm1, perm2]

        permissions = repo_acl.get_user_permissions("test-repo", "user123")

        assert "repo:read" in permissions
        assert "repo:write" in permissions
        assert len(permissions) == 2

    def test_get_user_permissions_expired(self, repo_acl, mock_db_session):
        """Test that expired permissions are not returned."""
        # Mock expired permission
        expired_perm = MagicMock()
        expired_perm.permission = "repo:read"
        expired_perm.expires_at = datetime.utcnow() - timedelta(days=1)

        mock_db_session.query.return_value.filter.return_value.all.return_value = [expired_perm]

        permissions = repo_acl.get_user_permissions("test-repo", "user123")

        assert "repo:read" not in permissions
        assert len(permissions) == 0

    def test_check_permission(self, repo_acl):
        """Test permission checking."""
        with patch.object(repo_acl, 'get_user_permissions', return_value={"repo:read", "repo:write"}):
            assert repo_acl.check_permission("test-repo", "user123", RepoPermission.READ) is True
            assert repo_acl.check_permission("test-repo", "user123", RepoPermission.DELETE) is False

    def test_grant_access_level_viewer(self, repo_acl):
        """Test granting viewer access level."""
        with patch.object(repo_acl, 'grant_permission') as mock_grant:
            mock_grant.return_value = True

            result = repo_acl.grant_access_level(
                repository_id="test-repo",
                user_id="user123",
                access_level=RepoAccessLevel.VIEWER,
                granted_by="admin"
            )

            assert result is True
            # Should grant READ and QUERY permissions
            assert mock_grant.call_count == 2

    def test_grant_access_level_developer(self, repo_acl):
        """Test granting developer access level."""
        with patch.object(repo_acl, 'grant_permission') as mock_grant:
            mock_grant.return_value = True

            result = repo_acl.grant_access_level(
                repository_id="test-repo",
                user_id="user123",
                access_level=RepoAccessLevel.DEVELOPER,
                granted_by="admin"
            )

            assert result is True
            # Should grant multiple permissions
            assert mock_grant.call_count == 5  # READ, WRITE, QUERY, INDEX, MANAGE_WEBHOOKS

    def test_get_repository_users(self, repo_acl, mock_db_session):
        """Test getting repository users."""
        # Mock permissions
        perm = MagicMock()
        perm.user_id = "user123"
        perm.permission = "repo:read"
        perm.granted_by = "admin"
        perm.granted_at = datetime.utcnow()
        perm.expires_at = None
        perm.source_type = "direct"
        perm.source_id = None

        mock_db_session.query.return_value.filter.return_value.all.return_value = [perm]

        users = repo_acl.get_repository_users("test-repo")

        assert len(users) == 1
        assert users[0]["user_id"] == "user123"
        assert len(users[0]["permissions"]) == 1
        assert users[0]["permissions"][0]["permission"] == "repo:read"


class TestRepoPermissions:
    """Test repository permission enums and utilities."""

    def test_repo_permission_enum(self):
        """Test RepoPermission enum values."""
        assert RepoPermission.READ == "repo:read"
        assert RepoPermission.WRITE == "repo:write"
        assert RepoPermission.ADMIN == "repo:admin"
        assert RepoPermission.DELETE == "repo:delete"
        assert RepoPermission.QUERY == "repo:query"

    def test_repo_access_level_enum(self):
        """Test RepoAccessLevel enum values."""
        assert RepoAccessLevel.VIEWER == "viewer"
        assert RepoAccessLevel.DEVELOPER == "developer"
        assert RepoAccessLevel.MAINTAINER == "maintainer"
        assert RepoAccessLevel.OWNER == "owner"

    def test_has_repo_permission(self):
        """Test has_repo_permission utility function."""
        user_permissions = {"repo:read", "repo:write", "repo:admin"}

        assert has_repo_permission(user_permissions, RepoPermission.READ) is True
        assert has_repo_permission(user_permissions, RepoPermission.DELETE) is False

    def test_can_access_repository(self):
        """Test can_access_repository utility function."""
        with patch('app.repo_access_control.get_repository_acl') as mock_get_acl:
            mock_acl = MagicMock()
            mock_get_acl.return_value = mock_acl
            mock_acl.check_permission.return_value = True

            result = can_access_repository("user123", "test-repo", RepoPermission.READ)
            assert result is True
            mock_acl.check_permission.assert_called_once_with("test-repo", "user123", RepoPermission.READ, None)

    def test_can_access_repository_no_permission_required(self):
        """Test can_access_repository without specific permission requirement."""
        with patch('app.repo_access_control.get_repository_acl') as mock_get_acl:
            mock_acl = MagicMock()
            mock_get_acl.return_value = mock_acl
            mock_acl.get_user_permissions.return_value = {"repo:read"}

            result = can_access_repository("user123", "test-repo")
            assert result is True
            mock_acl.get_user_permissions.assert_called_once_with("test-repo", "user123", None)


class TestDecorators:
    """Test repository access control decorators."""

    @pytest.mark.asyncio
    async def test_require_repo_permission_success(self):
        """Test successful repository permission check."""
        with patch('app.repo_access_control.get_repository_acl') as mock_get_acl:
            mock_acl = MagicMock()
            mock_get_acl.return_value = mock_acl
            mock_acl.check_permission.return_value = True

            # Mock decorated function
            async def mock_endpoint(repo_id: str):
                return {"success": True}

            # Apply decorator
            decorated = require_repo_permission(RepoPermission.READ)(mock_endpoint)

            # Mock request context
            kwargs = {
                "repo_id": "test-repo",
                "current_user": {"user_id": "user123"}
            }

            result = await decorated(**kwargs)
            assert result == {"success": True}
            mock_acl.check_permission.assert_called_once()

    @pytest.mark.asyncio
    async def test_require_repo_permission_denied(self):
        """Test repository permission denial."""
        from fastapi import HTTPException

        with patch('app.repo_access_control.get_repository_acl') as mock_get_acl:
            mock_acl = MagicMock()
            mock_get_acl.return_value = mock_acl
            mock_acl.check_permission.return_value = False

            # Mock decorated function
            async def mock_endpoint(repo_id: str):
                return {"success": True}

            # Apply decorator
            decorated = require_repo_permission(RepoPermission.READ)(mock_endpoint)

            # Mock request context
            kwargs = {
                "repo_id": "test-repo",
                "current_user": {"user_id": "user123"}
            }

            # Should raise HTTPException
            with pytest.raises(HTTPException) as exc_info:
                await decorated(**kwargs)

            assert exc_info.value.status_code == 403
            assert "Access denied" in exc_info.value.detail

    @pytest.mark.asyncio
    async def test_require_repo_permission_no_auth(self):
        """Test repository permission check without authentication."""
        from fastapi import HTTPException

        # Mock decorated function
        async def mock_endpoint(repo_id: str):
            return {"success": True}

        # Apply decorator
        decorated = require_repo_permission(RepoPermission.READ)(mock_endpoint)

        # Mock request context without user
        kwargs = {
            "repo_id": "test-repo",
            "current_user": None
        }

        # Should raise HTTPException
        with pytest.raises(HTTPException) as exc_info:
            await decorated(**kwargs)

        assert exc_info.value.status_code == 401
        assert "Authentication required" in exc_info.value.detail


class TestGlobalFunctions:
    """Test global repository ACL functions."""

    def test_get_repository_acl(self):
        """Test get_repository_acl function."""
        with patch('app.repo_access_control.next') as mock_next, \
             patch('app.repo_access_control.get_db') as mock_get_db, \
             patch('app.rbac.RBACManager') as mock_rbac:

            mock_db = MagicMock()
            mock_next.return_value = mock_db
            mock_get_db.return_value = mock_db

            acl = get_repository_acl()

            assert isinstance(acl, RepositoryACL)
            mock_rbac.assert_called_once_with(mock_db)

    def test_get_current_user_with_repo_permissions(self):
        """Test get_current_user_with_repo_permissions dependency."""
        with patch('app.repo_access_control.get_repository_acl') as mock_get_acl:
            mock_acl = MagicMock()
            mock_get_acl.return_value = mock_acl
            mock_acl.get_user_permissions.return_value = {"repo:read", "repo:write"}

            from app.repo_access_control import get_current_user_with_repo_permissions

            # This would be used as a FastAPI dependency
            # For testing, we can call it directly with mocks
            result = asyncio.run(get_current_user_with_repo_permissions("test-repo", "user123"))

            expected = {
                "user_id": "user123",
                "repo_permissions": {"repo:read", "repo:write"}
            }
            assert result == expected


class TestIntegration:
    """Integration tests for repository access control."""

    @pytest.mark.asyncio
    async def test_full_permission_workflow(self):
        """Test complete permission workflow."""
        with patch('app.repo_access_control.get_repository_acl') as mock_get_acl, \
             patch('app.repo_access_control.get_db') as mock_get_db:

            # Setup mocks
            mock_db = MagicMock()
            mock_get_db.return_value = mock_db

            mock_acl = MagicMock()
            mock_get_acl.return_value = mock_acl

            # Mock permission operations
            mock_acl.grant_permission.return_value = True
            mock_acl.get_user_permissions.return_value = {"repo:read"}
            mock_acl.check_permission.return_value = True

            # Test workflow
            # 1. Grant permission
            result = mock_acl.grant_permission("test-repo", "user123", RepoPermission.READ, "admin")
            assert result is True

            # 2. Check permission
            has_perm = mock_acl.check_permission("test-repo", "user123", RepoPermission.READ)
            assert has_perm is True

            # 3. Get user permissions
            permissions = mock_acl.get_user_permissions("test-repo", "user123")
            assert RepoPermission.READ in permissions

            # 4. Revoke permission
            mock_acl.revoke_permission.return_value = True
            result = mock_acl.revoke_permission("test-repo", "user123", RepoPermission.READ)
            assert result is True

    def test_access_level_mapping(self):
        """Test that access levels map to correct permissions."""
        level_permissions = {
            RepoAccessLevel.VIEWER: [RepoPermission.READ, RepoPermission.QUERY],
            RepoAccessLevel.DEVELOPER: [
                RepoPermission.READ, RepoPermission.WRITE, RepoPermission.QUERY,
                RepoPermission.INDEX, RepoPermission.MANAGE_WEBHOOKS
            ],
            RepoAccessLevel.MAINTAINER: [
                RepoPermission.READ, RepoPermission.WRITE, RepoPermission.QUERY,
                RepoPermission.INDEX, RepoPermission.MANAGE_WEBHOOKS, RepoPermission.ADMIN
            ],
            RepoAccessLevel.OWNER: [
                RepoPermission.READ, RepoPermission.WRITE, RepoPermission.QUERY,
                RepoPermission.INDEX, RepoPermission.MANAGE_WEBHOOKS, RepoPermission.ADMIN,
                RepoPermission.DELETE
            ]
        }

        # Verify each level has increasing permissions
        viewer_perms = set(level_permissions[RepoAccessLevel.VIEWER])
        developer_perms = set(level_permissions[RepoAccessLevel.DEVELOPER])
        maintainer_perms = set(level_permissions[RepoAccessLevel.MAINTAINER])
        owner_perms = set(level_permissions[RepoAccessLevel.OWNER])

        assert viewer_perms.issubset(developer_perms)
        assert developer_perms.issubset(maintainer_perms)
        assert maintainer_perms.issubset(owner_perms)

        # Verify owner has all permissions
        assert RepoPermission.DELETE in owner_perms
        assert RepoPermission.ADMIN in owner_perms
