"""
Repository permissions management API endpoints.

This module provides endpoints for managing repository-level access control,
including granting/revoking permissions, managing access levels, and
configuring access rules.
"""

from typing import List, Dict, Any, Optional
from fastapi import APIRouter, HTTPException, Depends, Query
from sqlalchemy.orm import Session
from pydantic import BaseModel, Field
import logging

from ..database import get_db
from ..rbac import require_permission, require_role, Role
from ..repo_access_control import (
    get_repository_acl, RepoPermission, RepoAccessLevel,
    RepositoryACL, require_repo_permission
)
from ..config import settings

logger = logging.getLogger(__name__)

router = APIRouter(
    prefix="/api/v1/repo-permissions",
    tags=["Repository Permissions"],
    responses={404: {"description": "Not found"}},
)


# Pydantic models for request/response
class PermissionGrantRequest(BaseModel):
    """Request model for granting permissions."""
    user_id: str = Field(..., description="User to grant permission to")
    permission: RepoPermission = Field(..., description="Permission to grant")
    expires_at: Optional[str] = Field(None, description="Optional expiration date (ISO 8601)")
    conditions: Optional[Dict[str, Any]] = Field(None, description="Additional conditions")


class AccessLevelGrantRequest(BaseModel):
    """Request model for granting access levels."""
    user_id: str = Field(..., description="User to grant access to")
    access_level: RepoAccessLevel = Field(..., description="Access level to grant")
    expires_at: Optional[str] = Field(None, description="Optional expiration date (ISO 8601)")


class AccessRuleCreateRequest(BaseModel):
    """Request model for creating access rules."""
    rule_name: str = Field(..., description="Name of the access rule")
    rule_type: str = Field(..., description="Type of rule: 'allow', 'deny', or 'conditional'")
    conditions: Dict[str, Any] = Field(..., description="Rule conditions")
    applies_to_users: Optional[List[str]] = Field(None, description="Users this rule applies to")
    applies_to_teams: Optional[List[str]] = Field(None, description="Teams this rule applies to")
    applies_to_roles: Optional[List[str]] = Field(None, description="Roles this rule applies to")
    priority: int = Field(0, description="Rule priority (higher numbers evaluated first)")


class RepositoryPermissionResponse(BaseModel):
    """Response model for repository permissions."""
    repository_id: str
    user_id: str
    permission: str
    granted_by: str
    granted_at: str
    expires_at: Optional[str] = None
    source_type: str
    source_id: Optional[str] = None
    is_active: bool


class RepositoryUserResponse(BaseModel):
    """Response model for repository users."""
    user_id: str
    permissions: List[Dict[str, Any]]
    granted_by: str
    granted_at: Optional[str] = None


class RepositoryAccessSummaryResponse(BaseModel):
    """Response model for repository access summary."""
    repository_id: str
    total_users: int
    users_by_access_level: Dict[str, int]
    active_permissions: int
    expired_permissions: int


# Dependency to get repository ACL
def get_repo_acl(db: Session = Depends(get_db)) -> RepositoryACL:
    """Get repository ACL instance."""
    from ..rbac import RBACManager
    rbac = RBACManager(db)
    return RepositoryACL(db, rbac)


@router.post("/{repository_id}/permissions")
@require_repo_permission(RepoPermission.ADMIN)
async def grant_permission(
    repository_id: str,
    request: PermissionGrantRequest,
    granted_by: str = None,  # Injected by auth middleware
    acl: RepositoryACL = Depends(get_repo_acl),
    db: Session = Depends(get_db)
):
    """
    Grant a specific permission to a user for a repository.

    Requires repository admin permission.
    """
    try:
        from datetime import datetime

        # Parse expiration date if provided
        expires_at = None
        if request.expires_at:
            try:
                expires_at = datetime.fromisoformat(request.expires_at.replace('Z', '+00:00'))
            except ValueError:
                raise HTTPException(status_code=400, detail="Invalid expiration date format")

        success = acl.grant_permission(
            repository_id=repository_id,
            user_id=request.user_id,
            permission=request.permission,
            granted_by=granted_by,
            expires_at=expires_at
        )

        if not success:
            raise HTTPException(status_code=500, detail="Failed to grant permission")

        logger.info(f"Granted {request.permission} to user {request.user_id} for repo {repository_id}")
        return {"message": f"Permission {request.permission} granted successfully"}

    except Exception as e:
        logger.error(f"Error granting permission: {e}")
        raise HTTPException(status_code=500, detail="Internal server error")


@router.delete("/{repository_id}/permissions/{user_id}/{permission}")
@require_repo_permission(RepoPermission.ADMIN)
async def revoke_permission(
    repository_id: str,
    user_id: str,
    permission: str,
    source_type: Optional[str] = Query(None, description="Filter by source type"),
    source_id: Optional[str] = Query(None, description="Filter by source ID"),
    acl: RepositoryACL = Depends(get_repo_acl)
):
    """
    Revoke a specific permission from a user for a repository.

    Requires repository admin permission.
    """
    try:
        # Validate permission
        try:
            perm_enum = RepoPermission(permission)
        except ValueError:
            raise HTTPException(status_code=400, detail=f"Invalid permission: {permission}")

        success = acl.revoke_permission(
            repository_id=repository_id,
            user_id=user_id,
            permission=perm_enum,
            source_type=source_type,
            source_id=source_id
        )

        if not success:
            raise HTTPException(status_code=500, detail="Failed to revoke permission")

        logger.info(f"Revoked {permission} from user {user_id} for repo {repository_id}")
        return {"message": f"Permission {permission} revoked successfully"}

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error revoking permission: {e}")
        raise HTTPException(status_code=500, detail="Internal server error")


@router.post("/{repository_id}/access-levels")
@require_repo_permission(RepoPermission.ADMIN)
async def grant_access_level(
    repository_id: str,
    request: AccessLevelGrantRequest,
    granted_by: str = None,  # Injected by auth middleware
    acl: RepositoryACL = Depends(get_repo_acl)
):
    """
    Grant a predefined access level to a user for a repository.

    Requires repository admin permission.
    """
    try:
        from datetime import datetime

        # Parse expiration date if provided
        expires_at = None
        if request.expires_at:
            try:
                expires_at = datetime.fromisoformat(request.expires_at.replace('Z', '+00:00'))
            except ValueError:
                raise HTTPException(status_code=400, detail="Invalid expiration date format")

        success = acl.grant_access_level(
            repository_id=repository_id,
            user_id=request.user_id,
            access_level=request.access_level,
            granted_by=granted_by
        )

        if not success:
            raise HTTPException(status_code=500, detail="Failed to grant access level")

        logger.info(f"Granted {request.access_level} access to user {request.user_id} for repo {repository_id}")
        return {"message": f"Access level {request.access_level} granted successfully"}

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error granting access level: {e}")
        raise HTTPException(status_code=500, detail="Internal server error")


@router.get("/{repository_id}/permissions")
@require_repo_permission(RepoPermission.ADMIN)
async def get_repository_permissions(
    repository_id: str,
    user_id: Optional[str] = Query(None, description="Filter by specific user"),
    permission: Optional[str] = Query(None, description="Filter by permission"),
    acl: RepositoryACL = Depends(get_repo_acl)
) -> List[RepositoryPermissionResponse]:
    """
    Get all permissions for a repository.

    Requires repository admin permission.
    """
    try:
        # For now, get all users and their permissions
        # In a production system, you'd want pagination and filtering
        users = acl.get_repository_users(repository_id)

        permissions = []
        for user in users:
            if user_id and user["user_id"] != user_id:
                continue

            for perm in user["permissions"]:
                if permission and perm["permission"] != permission:
                    continue

                permissions.append(RepositoryPermissionResponse(
                    repository_id=repository_id,
                    user_id=user["user_id"],
                    permission=perm["permission"],
                    granted_by=user["granted_by"],
                    granted_at=user["granted_at"],
                    expires_at=perm.get("expires_at"),
                    source_type=perm["source_type"],
                    source_id=perm.get("source_id"),
                    is_active=perm.get("expires_at") is None or perm["expires_at"] > datetime.utcnow().isoformat()
                ))

        return permissions

    except Exception as e:
        logger.error(f"Error getting repository permissions: {e}")
        raise HTTPException(status_code=500, detail="Internal server error")


@router.get("/{repository_id}/users")
@require_repo_permission(RepoPermission.ADMIN)
async def get_repository_users(
    repository_id: str,
    acl: RepositoryACL = Depends(get_repo_acl)
) -> List[RepositoryUserResponse]:
    """
    Get all users with permissions for a repository.

    Requires repository admin permission.
    """
    try:
        users = acl.get_repository_users(repository_id)
        return [RepositoryUserResponse(**user) for user in users]

    except Exception as e:
        logger.error(f"Error getting repository users: {e}")
        raise HTTPException(status_code=500, detail="Internal server error")


@router.get("/{repository_id}/access-summary")
@require_repo_permission(RepoPermission.ADMIN)
async def get_repository_access_summary(
    repository_id: str,
    acl: RepositoryACL = Depends(get_repo_acl)
) -> RepositoryAccessSummaryResponse:
    """
    Get a summary of repository access.

    Requires repository admin permission.
    """
    try:
        users = acl.get_repository_users(repository_id)

        # Count users by access level (simplified logic)
        access_levels = {
            "viewer": 0,
            "developer": 0,
            "maintainer": 0,
            "owner": 0
        }

        total_users = len(users)
        active_permissions = 0
        expired_permissions = 0

        for user in users:
            # Simple logic to determine access level from permissions
            permissions = [p["permission"] for p in user["permissions"]]
            active_perms = sum(1 for p in user["permissions"]
                             if not p.get("expires_at") or p["expires_at"] > datetime.utcnow().isoformat())

            active_permissions += active_perms
            expired_permissions += len(user["permissions"]) - active_perms

            # Determine access level (simplified)
            if any(p in permissions for p in ["repo:delete"]):
                access_levels["owner"] += 1
            elif any(p in permissions for p in ["repo:admin"]):
                access_levels["maintainer"] += 1
            elif any(p in permissions for p in ["repo:write"]):
                access_levels["developer"] += 1
            else:
                access_levels["viewer"] += 1

        return RepositoryAccessSummaryResponse(
            repository_id=repository_id,
            total_users=total_users,
            users_by_access_level=access_levels,
            active_permissions=active_permissions,
            expired_permissions=expired_permissions
        )

    except Exception as e:
        logger.error(f"Error getting repository access summary: {e}")
        raise HTTPException(status_code=500, detail="Internal server error")


@router.get("/user/{user_id}/repositories")
async def get_user_repositories(
    user_id: str,
    current_user_id: str = None,  # Injected by auth middleware
    db: Session = Depends(get_db)
):
    """
    Get all repositories a user has access to.

    Users can only see their own repositories unless they have admin permissions.
    """
    try:
        # Check if user is requesting their own repositories or has admin access
        if current_user_id != user_id:
            # Check if current user has admin permissions
            from ..rbac import RBACManager
            rbac = RBACManager(db)
            if not rbac.check_permission(current_user_id, "admin:users"):
                raise HTTPException(
                    status_code=403,
                    detail="Access denied. Can only view your own repositories."
                )

        # For now, return empty list - this would integrate with repository management
        # to return actual repositories the user has access to
        repositories = []

        return {"repositories": repositories, "total": len(repositories)}

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error getting user repositories: {e}")
        raise HTTPException(status_code=500, detail="Internal server error")


@router.post("/{repository_id}/access-rules")
@require_repo_permission(RepoPermission.ADMIN)
async def create_access_rule(
    repository_id: str,
    request: AccessRuleCreateRequest,
    created_by: str = None,  # Injected by auth middleware
    acl: RepositoryACL = Depends(get_repo_acl)
):
    """
    Create an access rule for a repository.

    Requires repository admin permission.
    """
    try:
        success = acl.create_access_rule(
            repository_id=repository_id,
            rule_name=request.rule_name,
            rule_type=request.rule_type,
            conditions=request.conditions,
            created_by=created_by,
            applies_to_users=request.applies_to_users,
            applies_to_teams=request.applies_to_teams,
            applies_to_roles=request.applies_to_roles,
            priority=request.priority
        )

        if not success:
            raise HTTPException(status_code=500, detail="Failed to create access rule")

        logger.info(f"Created access rule '{request.rule_name}' for repository {repository_id}")
        return {"message": f"Access rule '{request.rule_name}' created successfully"}

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error creating access rule: {e}")
        raise HTTPException(status_code=500, detail="Internal server error")


@router.get("/{repository_id}/my-permissions")
async def get_my_repository_permissions(
    repository_id: str,
    current_user_id: str = None,  # Injected by auth middleware
    acl: RepositoryACL = Depends(get_repo_acl)
):
    """
    Get current user's permissions for a repository.
    """
    try:
        if not current_user_id:
            raise HTTPException(status_code=401, detail="Authentication required")

        permissions = acl.get_user_permissions(repository_id, current_user_id)

        return {
            "repository_id": repository_id,
            "user_id": current_user_id,
            "permissions": list(permissions),
            "access_levels": {
                "viewer": RepoPermission.READ in permissions,
                "developer": RepoPermission.WRITE in permissions,
                "maintainer": RepoPermission.ADMIN in permissions,
                "owner": RepoPermission.DELETE in permissions
            }
        }

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error getting user repository permissions: {e}")
        raise HTTPException(status_code=500, detail="Internal server error")


# Import here to avoid circular import
from datetime import datetime
