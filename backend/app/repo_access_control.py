"""
Repository-level access control enforcement for TalkToGitLab.

This module provides fine-grained access control for repository operations,
ensuring users can only access repositories they have permission to use.
"""

import asyncio
from typing import Dict, List, Any, Optional, Set, Tuple
from functools import wraps
from fastapi import HTTPException, Depends
from sqlalchemy import Column, Integer, String, Text, DateTime, Boolean, ForeignKey, JSON
from sqlalchemy.orm import relationship, Session
from sqlalchemy import and_, or_
from enum import Enum
import logging

from .database import Base, get_db
from .rbac import RBACManager, Permission, ResourceType
from .config import settings

logger = logging.getLogger(__name__)


class RepoPermission(str, Enum):
    """Repository-specific permissions."""
    READ = "repo:read"
    WRITE = "repo:write"
    ADMIN = "repo:admin"
    DELETE = "repo:delete"
    QUERY = "repo:query"
    INDEX = "repo:index"
    MANAGE_WEBHOOKS = "repo:manage_webhooks"


class RepoAccessLevel(str, Enum):
    """Repository access levels for simplified permission management."""
    VIEWER = "viewer"      # Read-only access
    DEVELOPER = "developer"  # Read + write access
    MAINTAINER = "maintainer"  # Developer + admin access
    OWNER = "owner"        # Full control


class RepositoryPermission(Base):
    """Database model for repository-specific permissions."""
    __tablename__ = "repository_permissions"

    id = Column(Integer, primary_key=True, index=True)
    repository_id = Column(String(255), nullable=False, index=True)
    user_id = Column(String(255), nullable=False, index=True)
    organization_id = Column(Integer, nullable=True, index=True)

    # Permission details
    permission = Column(String(100), nullable=False)  # From RepoPermission enum
    granted_by = Column(String(255), nullable=False)  # User who granted permission
    granted_at = Column(DateTime, default=lambda: datetime.utcnow())

    # Optional constraints
    expires_at = Column(DateTime)
    conditions = Column(JSON)  # Additional conditions (e.g., IP restrictions, time limits)

    # Metadata
    is_inherited = Column(Boolean, default=False)  # Inherited from team/org
    source_type = Column(String(50))  # "direct", "team", "organization", "role"
    source_id = Column(String(255))  # ID of source (team_id, org_id, role_id)

    __table_args__ = (
        {'schema': None}
    )


class RepositoryAccessRule(Base):
    """Database model for repository access rules and policies."""
    __tablename__ = "repository_access_rules"

    id = Column(Integer, primary_key=True, index=True)
    repository_id = Column(String(255), nullable=False, index=True)
    organization_id = Column(Integer, nullable=True, index=True)

    # Rule definition
    rule_name = Column(String(255), nullable=False)
    rule_type = Column(String(50), nullable=False)  # "allow", "deny", "conditional"
    conditions = Column(JSON, nullable=False)  # Rule conditions

    # Rule scope
    applies_to_users = Column(JSON)  # List of user IDs or patterns
    applies_to_teams = Column(JSON)  # List of team IDs
    applies_to_roles = Column(JSON)  # List of role names

    # Rule metadata
    priority = Column(Integer, default=0)  # Higher priority rules are evaluated first
    is_active = Column(Boolean, default=True)
    created_by = Column(String(255), nullable=False)
    created_at = Column(DateTime, default=lambda: datetime.utcnow())
    updated_at = Column(DateTime, default=lambda: datetime.utcnow(), onupdate=lambda: datetime.utcnow())


class RepositoryACL:
    """Repository Access Control List manager."""

    def __init__(self, db_session: Session, rbac_manager: RBACManager):
        self.db = db_session
        self.rbac = rbac_manager

    def grant_permission(self, repository_id: str, user_id: str, permission: RepoPermission,
                        granted_by: str, organization_id: Optional[int] = None,
                        expires_at: Optional[datetime] = None,
                        source_type: str = "direct", source_id: Optional[str] = None) -> bool:
        """
        Grant a specific permission to a user for a repository.

        Args:
            repository_id: Repository identifier
            user_id: User to grant permission to
            permission: Permission to grant
            granted_by: User granting the permission
            organization_id: Organization context
            expires_at: Optional expiration date
            source_type: How permission was granted ("direct", "team", "organization", "role")
            source_id: Source identifier (team_id, org_id, etc.)

        Returns:
            True if permission granted successfully
        """
        try:
            # Check if permission already exists
            existing = self.db.query(RepositoryPermission).filter(
                and_(
                    RepositoryPermission.repository_id == repository_id,
                    RepositoryPermission.user_id == user_id,
                    RepositoryPermission.permission == permission,
                    RepositoryPermission.source_type == source_type,
                    RepositoryPermission.source_id == source_id
                )
            ).first()

            if existing:
                # Update existing permission
                existing.expires_at = expires_at
                existing.granted_at = datetime.utcnow()
                existing.granted_by = granted_by
            else:
                # Create new permission
                repo_perm = RepositoryPermission(
                    repository_id=repository_id,
                    user_id=user_id,
                    organization_id=organization_id,
                    permission=permission,
                    granted_by=granted_by,
                    expires_at=expires_at,
                    source_type=source_type,
                    source_id=source_id
                )
                self.db.add(repo_perm)

            self.db.commit()
            logger.info(f"Granted {permission} permission to user {user_id} for repository {repository_id}")
            return True

        except Exception as e:
            logger.error(f"Failed to grant permission: {e}")
            self.db.rollback()
            return False

    def revoke_permission(self, repository_id: str, user_id: str, permission: RepoPermission,
                         source_type: Optional[str] = None, source_id: Optional[str] = None) -> bool:
        """
        Revoke a specific permission from a user for a repository.

        Args:
            repository_id: Repository identifier
            user_id: User to revoke permission from
            permission: Permission to revoke
            source_type: Optional source type filter
            source_id: Optional source ID filter

        Returns:
            True if permission revoked successfully
        """
        try:
            query = self.db.query(RepositoryPermission).filter(
                and_(
                    RepositoryPermission.repository_id == repository_id,
                    RepositoryPermission.user_id == user_id,
                    RepositoryPermission.permission == permission
                )
            )

            if source_type:
                query = query.filter(RepositoryPermission.source_type == source_type)
            if source_id:
                query = query.filter(RepositoryPermission.source_id == source_id)

            permissions = query.all()

            for perm in permissions:
                self.db.delete(perm)

            self.db.commit()
            logger.info(f"Revoked {permission} permission from user {user_id} for repository {repository_id}")
            return True

        except Exception as e:
            logger.error(f"Failed to revoke permission: {e}")
            self.db.rollback()
            return False

    def get_user_permissions(self, repository_id: str, user_id: str,
                           organization_id: Optional[int] = None) -> Set[str]:
        """
        Get all permissions a user has for a specific repository.

        Args:
            repository_id: Repository identifier
            user_id: User identifier
            organization_id: Organization context

        Returns:
            Set of permission strings
        """
        try:
            # Get direct permissions
            direct_permissions = self.db.query(RepositoryPermission).filter(
                and_(
                    RepositoryPermission.repository_id == repository_id,
                    RepositoryPermission.user_id == user_id,
                    or_(
                        RepositoryPermission.expires_at.is_(None),
                        RepositoryPermission.expires_at > datetime.utcnow()
                    )
                )
            ).all()

            permissions = set()

            # Add direct permissions
            for perm in direct_permissions:
                permissions.add(perm.permission)

            # Check for inherited permissions from teams and organizations
            inherited_permissions = self._get_inherited_permissions(repository_id, user_id, organization_id)
            permissions.update(inherited_permissions)

            # Check access rules
            rule_permissions = self._evaluate_access_rules(repository_id, user_id, organization_id)
            permissions.update(rule_permissions)

            return permissions

        except Exception as e:
            logger.error(f"Failed to get user permissions: {e}")
            return set()

    def _get_inherited_permissions(self, repository_id: str, user_id: str,
                                 organization_id: Optional[int] = None) -> Set[str]:
        """
        Get permissions inherited from teams and organizations.

        Args:
            repository_id: Repository identifier
            user_id: User identifier
            organization_id: Organization context

        Returns:
            Set of inherited permissions
        """
        # This would integrate with team and organization management
        # For now, return empty set - implement when team/org management is available
        return set()

    def _evaluate_access_rules(self, repository_id: str, user_id: str,
                             organization_id: Optional[int] = None) -> Set[str]:
        """
        Evaluate repository access rules for a user.

        Args:
            repository_id: Repository identifier
            user_id: User identifier
            organization_id: Organization context

        Returns:
            Set of permissions granted by rules
        """
        # This would evaluate repository access rules
        # For now, return empty set - implement when rules are needed
        return set()

    def check_permission(self, repository_id: str, user_id: str, permission: RepoPermission,
                        organization_id: Optional[int] = None) -> bool:
        """
        Check if a user has a specific permission for a repository.

        Args:
            repository_id: Repository identifier
            user_id: User identifier
            permission: Permission to check
            organization_id: Organization context

        Returns:
            True if user has permission
        """
        user_permissions = self.get_user_permissions(repository_id, user_id, organization_id)
        return permission in user_permissions

    def grant_access_level(self, repository_id: str, user_id: str, access_level: RepoAccessLevel,
                          granted_by: str, organization_id: Optional[int] = None) -> bool:
        """
        Grant a predefined access level to a user for a repository.

        Args:
            repository_id: Repository identifier
            user_id: User to grant access to
            access_level: Access level to grant
            granted_by: User granting access
            organization_id: Organization context

        Returns:
            True if access level granted successfully
        """
        # Define permissions for each access level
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

        permissions = level_permissions.get(access_level, [])

        # Grant all permissions for this level
        success = True
        for permission in permissions:
            if not self.grant_permission(
                repository_id=repository_id,
                user_id=user_id,
                permission=permission,
                granted_by=granted_by,
                organization_id=organization_id,
                source_type="access_level",
                source_id=access_level
            ):
                success = False

        return success

    def get_repository_users(self, repository_id: str) -> List[Dict[str, Any]]:
        """
        Get all users with permissions for a repository.

        Args:
            repository_id: Repository identifier

        Returns:
            List of user permission details
        """
        try:
            permissions = self.db.query(RepositoryPermission).filter(
                and_(
                    RepositoryPermission.repository_id == repository_id,
                    or_(
                        RepositoryPermission.expires_at.is_(None),
                        RepositoryPermission.expires_at > datetime.utcnow()
                    )
                )
            ).all()

            users = {}
            for perm in permissions:
                user_id = perm.user_id
                if user_id not in users:
                    users[user_id] = {
                        "user_id": user_id,
                        "permissions": [],
                        "granted_by": perm.granted_by,
                        "granted_at": perm.granted_at.isoformat() if perm.granted_at else None
                    }
                users[user_id]["permissions"].append({
                    "permission": perm.permission,
                    "source_type": perm.source_type,
                    "source_id": perm.source_id,
                    "expires_at": perm.expires_at.isoformat() if perm.expires_at else None
                })

            return list(users.values())

        except Exception as e:
            logger.error(f"Failed to get repository users: {e}")
            return []

    def create_access_rule(self, repository_id: str, rule_name: str, rule_type: str,
                          conditions: Dict[str, Any], created_by: str,
                          organization_id: Optional[int] = None,
                          applies_to_users: Optional[List[str]] = None,
                          applies_to_teams: Optional[List[str]] = None,
                          applies_to_roles: Optional[List[str]] = None,
                          priority: int = 0) -> bool:
        """
        Create a repository access rule.

        Args:
            repository_id: Repository identifier
            rule_name: Name of the rule
            rule_type: Type of rule ("allow", "deny", "conditional")
            conditions: Rule conditions
            created_by: User creating the rule
            organization_id: Organization context
            applies_to_users: Users this rule applies to
            applies_to_teams: Teams this rule applies to
            applies_to_roles: Roles this rule applies to
            priority: Rule priority (higher numbers evaluated first)

        Returns:
            True if rule created successfully
        """
        try:
            rule = RepositoryAccessRule(
                repository_id=repository_id,
                organization_id=organization_id,
                rule_name=rule_name,
                rule_type=rule_type,
                conditions=conditions,
                applies_to_users=applies_to_users or [],
                applies_to_teams=applies_to_teams or [],
                applies_to_roles=applies_to_roles or [],
                priority=priority,
                created_by=created_by
            )

            self.db.add(rule)
            self.db.commit()

            logger.info(f"Created access rule '{rule_name}' for repository {repository_id}")
            return True

        except Exception as e:
            logger.error(f"Failed to create access rule: {e}")
            self.db.rollback()
            return False

    def audit_access(self, repository_id: str, user_id: str, action: str,
                   resource: str, success: bool, details: Optional[Dict[str, Any]] = None):
        """
        Audit repository access attempts.

        Args:
            repository_id: Repository identifier
            user_id: User identifier
            action: Action performed
            resource: Resource accessed
            success: Whether access was successful
            details: Additional audit details
        """
        # This would integrate with the audit system
        # For now, just log the access attempt
        status = "SUCCESS" if success else "DENIED"
        logger.info(f"REPO_ACCESS_AUDIT: {status} - User {user_id} {action} on {resource} in repo {repository_id}")


# Global ACL instance
_repo_acl = None


def get_repository_acl() -> RepositoryACL:
    """Get global repository ACL instance."""
    global _repo_acl
    if _repo_acl is None:
        db = next(get_db())
        rbac = RBACManager(db)
        _repo_acl = RepositoryACL(db, rbac)
    return _repo_acl


# FastAPI dependencies and decorators
async def get_current_user_with_repo_permissions(repository_id: str, user_id: str = None) -> Dict[str, Any]:
    """
    Get current user with their repository-specific permissions.

    Args:
        repository_id: Repository to check permissions for
        user_id: Current user ID

    Returns:
        User info with repository permissions
    """
    if not user_id:
        return {"repo_permissions": set()}

    acl = get_repository_acl()
    repo_permissions = acl.get_user_permissions(repository_id, user_id)

    return {
        "user_id": user_id,
        "repo_permissions": repo_permissions
    }


def require_repo_permission(permission: RepoPermission, repository_param: str = "repo_id"):
    """
    Decorator to require specific repository permission for an endpoint.

    Args:
        permission: Required permission
        repository_param: Parameter name containing repository ID
    """
    def decorator(func):
        @wraps(func)
        async def wrapper(*args, **kwargs):
            # Extract repository ID from parameters
            repo_id = kwargs.get(repository_param)
            if not repo_id:
                raise HTTPException(status_code=400, detail="Repository ID required")

            # Extract current user from kwargs
            current_user = kwargs.get("current_user")
            if not current_user or "user_id" not in current_user:
                raise HTTPException(status_code=401, detail="Authentication required")

            user_id = current_user["user_id"]

            # Check repository permission
            acl = get_repository_acl()
            if not acl.check_permission(repo_id, user_id, permission):
                # Audit the access denial
                acl.audit_access(repo_id, user_id, "access_denied", f"endpoint:{func.__name__}", False)

                raise HTTPException(
                    status_code=403,
                    detail=f"Access denied. Required repository permission: {permission}"
                )

            # Audit successful access
            acl.audit_access(repo_id, user_id, "access_granted", f"endpoint:{func.__name__}", True)

            return await func(*args, **kwargs)
        return wrapper
    return decorator


def require_any_repo_permission(permissions: List[RepoPermission], repository_param: str = "repo_id"):
    """
    Decorator to require any of the specified repository permissions.

    Args:
        permissions: List of acceptable permissions
        repository_param: Parameter name containing repository ID
    """
    def decorator(func):
        @wraps(func)
        async def wrapper(*args, **kwargs):
            repo_id = kwargs.get(repository_param)
            if not repo_id:
                raise HTTPException(status_code=400, detail="Repository ID required")

            current_user = kwargs.get("current_user")
            if not current_user or "user_id" not in current_user:
                raise HTTPException(status_code=401, detail="Authentication required")

            user_id = current_user["user_id"]

            acl = get_repository_acl()
            user_permissions = acl.get_user_permissions(repo_id, user_id)

            if not any(perm in user_permissions for perm in permissions):
                acl.audit_access(repo_id, user_id, "access_denied", f"endpoint:{func.__name__}", False)

                raise HTTPException(
                    status_code=403,
                    detail=f"Access denied. Required one of repository permissions: {permissions}"
                )

            acl.audit_access(repo_id, user_id, "access_granted", f"endpoint:{func.__name__}", True)

            return await func(*args, **kwargs)
        return wrapper
    return decorator


def require_repo_access_level(access_level: RepoAccessLevel, repository_param: str = "repo_id"):
    """
    Decorator to require a minimum repository access level.

    Args:
        access_level: Required access level
        repository_param: Parameter name containing repository ID
    """
    # Define permission requirements for each access level
    level_requirements = {
        RepoAccessLevel.VIEWER: [RepoPermission.READ],
        RepoAccessLevel.DEVELOPER: [RepoPermission.WRITE],
        RepoAccessLevel.MAINTAINER: [RepoPermission.ADMIN],
        RepoAccessLevel.OWNER: [RepoPermission.DELETE]
    }

    required_permissions = level_requirements.get(access_level, [RepoPermission.READ])

    # Use the any permission decorator
    return require_any_repo_permission(required_permissions, repository_param)


# Utility functions
def has_repo_permission(user_repo_permissions: Set[str], required_permission: RepoPermission) -> bool:
    """Check if user has a specific repository permission."""
    return required_permission in user_repo_permissions


def has_any_repo_permission(user_repo_permissions: Set[str], required_permissions: List[RepoPermission]) -> bool:
    """Check if user has any of the required repository permissions."""
    return any(perm in user_repo_permissions for perm in required_permissions)


def can_access_repository(user_id: str, repository_id: str, required_permission: Optional[RepoPermission] = None,
                         organization_id: Optional[int] = None) -> bool:
    """
    Check if a user can access a repository with optional permission requirement.

    Args:
        user_id: User identifier
        repository_id: Repository identifier
        required_permission: Optional specific permission required
        organization_id: Organization context

    Returns:
        True if access is allowed
    """
    acl = get_repository_acl()

    if required_permission:
        return acl.check_permission(repository_id, user_id, required_permission, organization_id)
    else:
        # Just check if user has any permissions for the repository
        permissions = acl.get_user_permissions(repository_id, user_id, organization_id)
        return len(permissions) > 0


# Import here to avoid circular import
from datetime import datetime
