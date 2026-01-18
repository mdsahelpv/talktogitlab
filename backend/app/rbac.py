from typing import Dict, List, Any, Optional, Set
from datetime import datetime
from sqlalchemy import Column, Integer, String, Text, DateTime, Boolean, JSON, ForeignKey, Table
from sqlalchemy.orm import relationship, Session
from sqlalchemy import and_, or_
from enum import Enum
from functools import wraps
from fastapi import HTTPException, Depends

from .database import Base, get_db


class Permission(str, Enum):
    """System permissions."""
    # Repository permissions
    REPO_READ = "repo:read"
    REPO_WRITE = "repo:write"
    REPO_ADMIN = "repo:admin"
    REPO_DELETE = "repo:delete"

    # Query permissions
    QUERY_READ = "query:read"
    QUERY_EXECUTE = "query:execute"

    # Model permissions
    MODEL_READ = "model:read"
    MODEL_MANAGE = "model:manage"

    # Graph permissions
    GRAPH_READ = "graph:read"
    GRAPH_ANALYZE = "graph:analyze"

    # Audit permissions
    AUDIT_READ = "audit:read"
    AUDIT_ADMIN = "audit:admin"

    # Admin permissions
    ADMIN_SYSTEM = "admin:system"
    ADMIN_USERS = "admin:users"
    ADMIN_SECURITY = "admin:security"

    # Organization permissions
    ORG_MANAGE = "org:manage"
    ORG_MEMBER_MANAGE = "org:member_manage"


class Role(str, Enum):
    """Predefined system roles."""
    SUPER_ADMIN = "super_admin"
    ORG_ADMIN = "org_admin"
    TEAM_LEAD = "team_lead"
    DEVELOPER = "developer"
    AUDITOR = "auditor"
    VIEWER = "viewer"


class ResourceType(str, Enum):
    """Resource types for permission checking."""
    REPOSITORY = "repository"
    ORGANIZATION = "organization"
    TEAM = "team"
    USER = "user"
    SYSTEM = "system"


# Association tables for many-to-many relationships
role_permissions = Table(
    'role_permissions',
    Base.metadata,
    Column('role_id', Integer, ForeignKey('roles.id'), primary_key=True),
    Column('permission', String(100), primary_key=True)
)

user_roles = Table(
    'user_roles',
    Base.metadata,
    Column('user_id', String(255), primary_key=True),
    Column('role_id', Integer, ForeignKey('roles.id'), primary_key=True),
    Column('resource_type', String(50)),
    Column('resource_id', String(255))
)


class RoleDB(Base):
    """Database model for roles."""
    __tablename__ = "roles"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(100), nullable=False, unique=True)
    description = Column(Text)
    is_system_role = Column(Boolean, default=False)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    # Permissions (many-to-many)
    permissions = relationship("Permission", secondary=role_permissions, backref="roles")

    # Users with this role
    users = relationship("UserRole", back_populates="role")


class UserRole(Base):
    """Database model for user-role assignments."""
    __tablename__ = "user_roles"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(String(255), nullable=False, index=True)
    role_id = Column(Integer, ForeignKey('roles.id'), nullable=False)

    # Optional resource scoping (e.g., role applies only to specific repo/org)
    resource_type = Column(String(50))  # "repository", "organization", etc.
    resource_id = Column(String(255))   # Specific resource ID

    # Assignment metadata
    assigned_by = Column(String(255))  # User who assigned the role
    assigned_at = Column(DateTime, default=datetime.utcnow)
    expires_at = Column(DateTime)  # Optional expiration

    role = relationship("RoleDB", back_populates="users")


class Permission(Base):
    """Database model for permissions (for extensibility)."""
    __tablename__ = "permissions"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(100), nullable=False, unique=True)
    description = Column(Text)
    resource_type = Column(String(50))
    action = Column(String(50))


class RBACManager:
    """Central RBAC management system."""

    def __init__(self, db_session: Session):
        self.db = db_session

    def create_role(self, name: str, description: str = "", permissions: List[str] = None) -> RoleDB:
        """Create a new role with permissions."""
        role = RoleDB(
            name=name,
            description=description,
            is_system_role=False
        )

        if permissions:
            # Add permissions to role
            for perm_name in permissions:
                # Create permission if it doesn't exist
                perm = self.db.query(Permission).filter(Permission.name == perm_name).first()
                if not perm:
                    perm = Permission(name=perm_name)
                    self.db.add(perm)
                role.permissions.append(perm)

        self.db.add(role)
        self.db.commit()
        self.db.refresh(role)
        return role

    def assign_role_to_user(
        self,
        user_id: str,
        role_name: str,
        assigned_by: str,
        resource_type: str = None,
        resource_id: str = None,
        expires_at: datetime = None
    ) -> bool:
        """Assign a role to a user."""
        # Get role
        role = self.db.query(RoleDB).filter(RoleDB.name == role_name).first()
        if not role:
            return False

        # Check if assignment already exists
        existing = self.db.query(UserRole).filter(
            and_(
                UserRole.user_id == user_id,
                UserRole.role_id == role.id,
                UserRole.resource_type == resource_type,
                UserRole.resource_id == resource_id
            )
        ).first()

        if existing:
            # Update existing assignment
            existing.expires_at = expires_at
            existing.assigned_at = datetime.utcnow()
            existing.assigned_by = assigned_by
        else:
            # Create new assignment
            user_role = UserRole(
                user_id=user_id,
                role_id=role.id,
                resource_type=resource_type,
                resource_id=resource_id,
                assigned_by=assigned_by,
                expires_at=expires_at
            )
            self.db.add(user_role)

        self.db.commit()
        return True

    def revoke_role_from_user(
        self,
        user_id: str,
        role_name: str,
        resource_type: str = None,
        resource_id: str = None
    ) -> bool:
        """Revoke a role from a user."""
        # Get role
        role = self.db.query(RoleDB).filter(RoleDB.name == role_name).first()
        if not role:
            return False

        # Find and delete assignment
        assignment = self.db.query(UserRole).filter(
            and_(
                UserRole.user_id == user_id,
                UserRole.role_id == role.id,
                UserRole.resource_type == resource_type,
                UserRole.resource_id == resource_id
            )
        ).first()

        if assignment:
            self.db.delete(assignment)
            self.db.commit()
            return True

        return False

    def get_user_permissions(
        self,
        user_id: str,
        resource_type: str = None,
        resource_id: str = None
    ) -> Set[str]:
        """Get all permissions for a user, optionally scoped to a resource."""
        # Get all user roles (global + resource-specific)
        query = self.db.query(UserRole).filter(UserRole.user_id == user_id)

        # Include global roles and resource-specific roles
        if resource_type and resource_id:
            query = query.filter(
                or_(
                    UserRole.resource_type.is_(None),  # Global roles
                    and_(
                        UserRole.resource_type == resource_type,
                        UserRole.resource_id == resource_id
                    )
                )
            )
        else:
            # Only global roles for general permission check
            query = query.filter(UserRole.resource_type.is_(None))

        user_roles = query.all()

        permissions = set()
        for user_role in user_roles:
            # Check if role is expired
            if user_role.expires_at and user_role.expires_at < datetime.utcnow():
                continue

            # Add permissions from role
            for perm in user_role.role.permissions:
                permissions.add(perm.name)

        return permissions

    def check_permission(
        self,
        user_id: str,
        permission: str,
        resource_type: str = None,
        resource_id: str = None
    ) -> bool:
        """Check if user has a specific permission."""
        user_permissions = self.get_user_permissions(user_id, resource_type, resource_id)
        return permission in user_permissions

    def get_user_roles(self, user_id: str) -> List[Dict[str, Any]]:
        """Get all roles assigned to a user."""
        user_roles = self.db.query(UserRole).filter(UserRole.user_id == user_id).all()

        roles = []
        for user_role in user_roles:
            roles.append({
                "role_name": user_role.role.name,
                "description": user_role.role.description,
                "resource_type": user_role.resource_type,
                "resource_id": user_role.resource_id,
                "assigned_by": user_role.assigned_by,
                "assigned_at": user_role.assigned_at.isoformat() if user_role.assigned_at else None,
                "expires_at": user_role.expires_at.isoformat() if user_role.expires_at else None
            })

        return roles

    def initialize_system_roles(self):
        """Initialize predefined system roles with default permissions."""
        system_roles = {
            Role.SUPER_ADMIN: [
                Permission.ADMIN_SYSTEM,
                Permission.ADMIN_USERS,
                Permission.ADMIN_SECURITY,
                Permission.AUDIT_ADMIN,
                Permission.ORG_MANAGE,
                Permission.REPO_ADMIN,
                Permission.MODEL_MANAGE,
                Permission.GRAPH_ANALYZE
            ],
            Role.ORG_ADMIN: [
                Permission.ORG_MANAGE,
                Permission.ORG_MEMBER_MANAGE,
                Permission.REPO_ADMIN,
                Permission.AUDIT_READ,
                Permission.MODEL_MANAGE
            ],
            Role.TEAM_LEAD: [
                Permission.REPO_READ,
                Permission.REPO_WRITE,
                Permission.QUERY_EXECUTE,
                Permission.GRAPH_READ,
                Permission.ORG_MEMBER_MANAGE
            ],
            Role.DEVELOPER: [
                Permission.REPO_READ,
                Permission.REPO_WRITE,
                Permission.QUERY_EXECUTE,
                Permission.GRAPH_READ,
                Permission.MODEL_READ
            ],
            Role.AUDITOR: [
                Permission.AUDIT_READ,
                Permission.REPO_READ,
                Permission.QUERY_READ,
                Permission.GRAPH_READ
            ],
            Role.VIEWER: [
                Permission.REPO_READ,
                Permission.QUERY_READ,
                Permission.GRAPH_READ
            ]
        }

        for role_name, permissions in system_roles.items():
            # Check if role exists
            existing_role = self.db.query(RoleDB).filter(RoleDB.name == role_name).first()
            if not existing_role:
                role = RoleDB(
                    name=role_name,
                    description=f"System role: {role_name}",
                    is_system_role=True
                )

                # Add permissions
                for perm_name in permissions:
                    perm = self.db.query(Permission).filter(Permission.name == perm_name).first()
                    if not perm:
                        perm = Permission(name=perm_name)
                        self.db.add(perm)
                    role.permissions.append(perm)

                self.db.add(role)

        self.db.commit()


# Global RBAC manager instance
rbac_manager = RBACManager(get_db())


# FastAPI dependencies and decorators
async def get_current_user_with_permissions(user_id: str = None) -> Dict[str, Any]:
    """Get current user with their permissions."""
    if not user_id:
        return {"permissions": set()}

    permissions = rbac_manager.get_user_permissions(user_id)
    roles = rbac_manager.get_user_roles(user_id)

    return {
        "user_id": user_id,
        "permissions": permissions,
        "roles": roles
    }


def require_permission(permission: str, resource_type: str = None, resource_id: str = None):
    """Decorator to require specific permission for an endpoint."""
    def decorator(func):
        @wraps(func)
        async def wrapper(*args, **kwargs):
            # Extract current user from kwargs (injected by dependency)
            current_user = kwargs.get("current_user")
            if not current_user or "user_id" not in current_user:
                raise HTTPException(status_code=401, detail="Authentication required")

            user_id = current_user["user_id"]

            # Check permission
            if not rbac_manager.check_permission(user_id, permission, resource_type, resource_id):
                raise HTTPException(
                    status_code=403,
                    detail=f"Access denied. Required permission: {permission}"
                )

            return await func(*args, **kwargs)
        return wrapper
    return decorator


def require_role(role: str, resource_type: str = None, resource_id: str = None):
    """Decorator to require specific role for an endpoint."""
    def decorator(func):
        @wraps(func)
        async def wrapper(*args, **kwargs):
            # Extract current user from kwargs
            current_user = kwargs.get("current_user")
            if not current_user or "roles" not in current_user:
                raise HTTPException(status_code=401, detail="Authentication required")

            user_roles = current_user["roles"]
            has_role = any(
                r["role_name"] == role and
                (not resource_type or r.get("resource_type") == resource_type) and
                (not resource_id or r.get("resource_id") == resource_id)
                for r in user_roles
            )

            if not has_role:
                raise HTTPException(
                    status_code=403,
                    detail=f"Access denied. Required role: {role}"
                )

            return await func(*args, **kwargs)
        return wrapper
    return decorator


def require_any_permission(permissions: List[str], resource_type: str = None, resource_id: str = None):
    """Decorator to require any of the specified permissions."""
    def decorator(func):
        @wraps(func)
        async def wrapper(*args, **kwargs):
            current_user = kwargs.get("current_user")
            if not current_user or "user_id" not in current_user:
                raise HTTPException(status_code=401, detail="Authentication required")

            user_id = current_user["user_id"]
            user_permissions = rbac_manager.get_user_permissions(user_id, resource_type, resource_id)

            if not any(perm in user_permissions for perm in permissions):
                raise HTTPException(
                    status_code=403,
                    detail=f"Access denied. Required one of: {permissions}"
                )

            return await func(*args, **kwargs)
        return wrapper
    return decorator


# Utility functions for permission checking
def has_permission(user_permissions: Set[str], required_permission: str) -> bool:
    """Check if user has a specific permission."""
    return required_permission in user_permissions


def has_any_permission(user_permissions: Set[str], required_permissions: List[str]) -> bool:
    """Check if user has any of the required permissions."""
    return any(perm in user_permissions for perm in required_permissions)


def has_role(user_roles: List[Dict[str, Any]], required_role: str, resource_type: str = None, resource_id: str = None) -> bool:
    """Check if user has a specific role."""
    return any(
        r["role_name"] == required_role and
        (not resource_type or r.get("resource_type") == resource_type) and
        (not resource_id or r.get("resource_id") == resource_id)
        for r in user_roles
    )


# Import here to avoid circular import
# Removed bottom import
