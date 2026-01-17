from fastapi import APIRouter, HTTPException, Depends
from typing import List, Dict, Any, Optional
from pydantic import BaseModel
from datetime import datetime

from ..rbac import rbac_manager, get_current_user_with_permissions, require_role, require_permission
from ..routers.enterprise_auth import get_current_user as get_auth_user

router = APIRouter()

class RoleCreateRequest(BaseModel):
    name: str
    description: str = ""
    permissions: List[str] = []

class RoleAssignmentRequest(BaseModel):
    user_id: str
    role_name: str
    resource_type: Optional[str] = None
    resource_id: Optional[str] = None
    expires_at: Optional[datetime] = None

class RoleRevocationRequest(BaseModel):
    user_id: str
    role_name: str
    resource_type: Optional[str] = None
    resource_id: Optional[str] = None

@router.post("/roles")
async def create_role(
    request: RoleCreateRequest,
    current_user: Dict[str, Any] = Depends(get_current_user_with_permissions)
) -> Dict[str, Any]:
    """Create a new role with permissions. Requires admin permissions."""
    # Check permissions
    if "admin:users" not in current_user.get("permissions", set()):
        raise HTTPException(status_code=403, detail="Admin permissions required")

    try:
        role = rbac_manager.create_role(
            name=request.name,
            description=request.description,
            permissions=request.permissions
        )

        return {
            "role_id": role.id,
            "name": role.name,
            "description": role.description,
            "permissions": [p.name for p in role.permissions],
            "created_at": role.created_at.isoformat()
        }

    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to create role: {str(e)}")

@router.get("/roles")
async def list_roles(
    current_user: Dict[str, Any] = Depends(get_current_user_with_permissions)
) -> Dict[str, Any]:
    """List all roles."""
    # Basic auth check
    if not current_user.get("user_id"):
        raise HTTPException(status_code=401, detail="Authentication required")

    try:
        # Get all roles from database
        from ..database import get_db
        from ..rbac import RoleDB

        db = get_db()
        roles = db.query(RoleDB).all()

        role_list = []
        for role in roles:
            role_list.append({
                "id": role.id,
                "name": role.name,
                "description": role.description,
                "is_system_role": role.is_system_role,
                "permissions": [p.name for p in role.permissions],
                "created_at": role.created_at.isoformat() if role.created_at else None
            })

        db.close()
        return {"roles": role_list}

    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to list roles: {str(e)}")

@router.post("/assign-role")
async def assign_role_to_user(
    request: RoleAssignmentRequest,
    current_user: Dict[str, Any] = Depends(get_current_user_with_permissions)
) -> Dict[str, Any]:
    """Assign a role to a user. Requires admin permissions."""
    # Check permissions
    if "admin:users" not in current_user.get("permissions", set()):
        raise HTTPException(status_code=403, detail="Admin permissions required")

    try:
        success = rbac_manager.assign_role_to_user(
            user_id=request.user_id,
            role_name=request.role_name,
            assigned_by=current_user["user_id"],
            resource_type=request.resource_type,
            resource_id=request.resource_id,
            expires_at=request.expires_at
        )

        if not success:
            raise HTTPException(status_code=400, detail="Failed to assign role")

        return {
            "message": "Role assigned successfully",
            "user_id": request.user_id,
            "role_name": request.role_name,
            "resource_type": request.resource_type,
            "resource_id": request.resource_id
        }

    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to assign role: {str(e)}")

@router.post("/revoke-role")
async def revoke_role_from_user(
    request: RoleRevocationRequest,
    current_user: Dict[str, Any] = Depends(get_current_user_with_permissions)
) -> Dict[str, Any]:
    """Revoke a role from a user. Requires admin permissions."""
    # Check permissions
    if "admin:users" not in current_user.get("permissions", set()):
        raise HTTPException(status_code=403, detail="Admin permissions required")

    try:
        success = rbac_manager.revoke_role_from_user(
            user_id=request.user_id,
            role_name=request.role_name,
            resource_type=request.resource_type,
            resource_id=request.resource_id
        )

        if not success:
            raise HTTPException(status_code=404, detail="Role assignment not found")

        return {
            "message": "Role revoked successfully",
            "user_id": request.user_id,
            "role_name": request.role_name
        }

    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to revoke role: {str(e)}")

@router.get("/users/{user_id}/roles")
async def get_user_roles(
    user_id: str,
    current_user: Dict[str, Any] = Depends(get_current_user_with_permissions)
) -> Dict[str, Any]:
    """Get roles assigned to a user."""
    # Check permissions - users can see their own roles, admins can see all
    if (user_id != current_user.get("user_id") and
        "admin:users" not in current_user.get("permissions", set())):
        raise HTTPException(status_code=403, detail="Access denied")

    try:
        roles = rbac_manager.get_user_roles(user_id)
        permissions = rbac_manager.get_user_permissions(user_id)

        return {
            "user_id": user_id,
            "roles": roles,
            "permissions": list(permissions)
        }

    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to get user roles: {str(e)}")

@router.get("/users/{user_id}/permissions")
async def get_user_permissions(
    user_id: str,
    resource_type: Optional[str] = None,
    resource_id: Optional[str] = None,
    current_user: Dict[str, Any] = Depends(get_current_user_with_permissions)
) -> Dict[str, Any]:
    """Get permissions for a user, optionally scoped to a resource."""
    # Check permissions - users can see their own permissions, admins can see all
    if (user_id != current_user.get("user_id") and
        "admin:users" not in current_user.get("permissions", set())):
        raise HTTPException(status_code=403, detail="Access denied")

    try:
        permissions = rbac_manager.get_user_permissions(user_id, resource_type, resource_id)

        return {
            "user_id": user_id,
            "resource_type": resource_type,
            "resource_id": resource_id,
            "permissions": list(permissions)
        }

    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to get user permissions: {str(e)}")

@router.post("/check-permission")
async def check_user_permission(
    permission: str,
    resource_type: Optional[str] = None,
    resource_id: Optional[str] = None,
    current_user: Dict[str, Any] = Depends(get_current_user_with_permissions)
) -> Dict[str, Any]:
    """Check if current user has a specific permission."""
    if not current_user.get("user_id"):
        raise HTTPException(status_code=401, detail="Authentication required")

    try:
        has_perm = rbac_manager.check_permission(
            current_user["user_id"],
            permission,
            resource_type,
            resource_id
        )

        return {
            "user_id": current_user["user_id"],
            "permission": permission,
            "resource_type": resource_type,
            "resource_id": resource_id,
            "has_permission": has_perm
        }

    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to check permission: {str(e)}")

@router.post("/initialize-system-roles")
async def initialize_system_roles(
    current_user: Dict[str, Any] = Depends(get_current_user_with_permissions)
) -> Dict[str, Any]:
    """Initialize predefined system roles. Requires super admin."""
    # Check permissions
    if "admin:system" not in current_user.get("permissions", set()):
        raise HTTPException(status_code=403, detail="Super admin permissions required")

    try:
        rbac_manager.initialize_system_roles()

        return {
            "message": "System roles initialized successfully",
            "roles_created": [
                "super_admin", "org_admin", "team_lead",
                "developer", "auditor", "viewer"
            ]
        }

    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to initialize system roles: {str(e)}")

@router.get("/permissions")
async def list_permissions(
    current_user: Dict[str, Any] = Depends(get_current_user_with_permissions)
) -> Dict[str, Any]:
    """List all available permissions."""
    # Basic auth check
    if not current_user.get("user_id"):
        raise HTTPException(status_code=401, detail="Authentication required")

    try:
        from ..database import get_db
        from ..rbac import Permission

        db = get_db()
        permissions = db.query(Permission).all()

        perm_list = []
        for perm in permissions:
            perm_list.append({
                "id": perm.id,
                "name": perm.name,
                "description": perm.description,
                "resource_type": perm.resource_type,
                "action": perm.action
            })

        db.close()
        return {"permissions": perm_list}

    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to list permissions: {str(e)}")
