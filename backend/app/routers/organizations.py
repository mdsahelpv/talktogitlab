from fastapi import APIRouter, HTTPException, Depends, Query
from sqlalchemy.orm import Session
from typing import List, Optional, Dict, Any
from pydantic import BaseModel, EmailStr
from datetime import datetime

from ..database import get_db, db_manager, User, Organization, Team
from ..rbac import require_permission, get_current_user_with_permissions

router = APIRouter()

# Pydantic models for API requests/responses
class OrganizationCreate(BaseModel):
    name: str
    display_name: Optional[str] = None
    description: Optional[str] = None
    domain: Optional[str] = None
    settings: Optional[Dict[str, Any]] = None
    max_users: Optional[int] = None
    max_repos: Optional[int] = None
    max_teams: Optional[int] = None

class OrganizationUpdate(BaseModel):
    display_name: Optional[str] = None
    description: Optional[str] = None
    domain: Optional[str] = None
    settings: Optional[Dict[str, Any]] = None
    max_users: Optional[int] = None
    max_repos: Optional[int] = None
    max_teams: Optional[int] = None
    is_active: Optional[bool] = None

class OrganizationResponse(BaseModel):
    id: int
    name: str
    display_name: Optional[str]
    description: Optional[str]
    domain: Optional[str]
    created_by: str
    owner_id: Optional[str]
    settings: Optional[Dict[str, Any]]
    is_active: bool
    max_users: Optional[int]
    max_repos: Optional[int]
    max_teams: Optional[int]
    user_count: int
    team_count: int
    created_at: datetime
    updated_at: datetime

class TeamCreate(BaseModel):
    name: str
    display_name: Optional[str] = None
    description: Optional[str] = None
    lead_id: Optional[str] = None
    settings: Optional[Dict[str, Any]] = None

class TeamUpdate(BaseModel):
    display_name: Optional[str] = None
    description: Optional[str] = None
    lead_id: Optional[str] = None
    settings: Optional[Dict[str, Any]] = None
    is_active: Optional[bool] = None

class TeamResponse(BaseModel):
    id: int
    name: str
    display_name: Optional[str]
    description: Optional[str]
    organization_id: int
    created_by: str
    lead_id: Optional[str]
    settings: Optional[Dict[str, Any]]
    is_active: bool
    user_count: int
    created_at: datetime
    updated_at: datetime

class UserResponse(BaseModel):
    id: str
    email: str
    username: Optional[str]
    name: Optional[str]
    avatar_url: Optional[str]
    provider: str
    is_active: bool
    created_at: datetime
    last_login: Optional[datetime]

# Helper functions
def organization_to_response(org: Organization, db: Session) -> OrganizationResponse:
    """Convert Organization model to response."""
    user_count = db.query(User).filter(User.organization_id == org.id).count()
    team_count = db.query(Team).filter(Team.organization_id == org.id).count()

    return OrganizationResponse(
        id=org.id,
        name=org.name,
        display_name=org.display_name,
        description=org.description,
        domain=org.domain,
        created_by=org.created_by,
        owner_id=org.owner_id,
        settings=org.settings,
        is_active=org.is_active,
        max_users=org.max_users,
        max_repos=org.max_repos,
        max_teams=org.max_teams,
        user_count=user_count,
        team_count=team_count,
        created_at=org.created_at,
        updated_at=org.updated_at
    )

def team_to_response(team: Team, db: Session) -> TeamResponse:
    """Convert Team model to response."""
    user_count = len(team.users)

    return TeamResponse(
        id=team.id,
        name=team.name,
        display_name=team.display_name,
        description=team.description,
        organization_id=team.organization_id,
        created_by=team.created_by,
        lead_id=team.lead_id,
        settings=team.settings,
        is_active=team.is_active,
        user_count=user_count,
        created_at=team.created_at,
        updated_at=team.updated_at
    )

# Organization endpoints
@router.post("/organizations", response_model=OrganizationResponse)
async def create_organization(
    org_data: OrganizationCreate,
    current_user: Dict[str, Any] = Depends(get_current_user_with_permissions),
    db: Session = Depends(get_db)
):
    """Create a new organization."""
    # Check permissions - superuser or org_admin
    if not (current_user.get("permissions", set()) & {"admin:system", "admin:users", "org:manage"}):
        raise HTTPException(status_code=403, detail="Insufficient permissions")

    user_id = current_user["user_id"]

    # Check if organization name already exists
    existing_org = db_manager.get_organization_by_name(org_data.name)
    if existing_org:
        raise HTTPException(status_code=400, detail="Organization name already exists")

    # Create organization
    org_dict = org_data.dict()
    org_dict["created_by"] = user_id
    org_dict["owner_id"] = user_id  # Creator is initial owner

    org = db_manager.create_organization(org_dict)

    return organization_to_response(org, db)

@router.get("/organizations", response_model=List[OrganizationResponse])
async def list_organizations(
    skip: int = Query(0, ge=0),
    limit: int = Query(100, ge=1, le=1000),
    current_user: Dict[str, Any] = Depends(get_current_user_with_permissions),
    db: Session = Depends(get_db)
):
    """List organizations."""
    # For now, only show organizations the user is a member of or has admin access
    user_id = current_user["user_id"]
    permissions = current_user.get("permissions", set())

    if "admin:system" in permissions or "admin:users" in permissions:
        # Admins can see all organizations
        orgs = db.query(Organization).offset(skip).limit(limit).all()
    else:
        # Regular users see organizations they're members of
        user_orgs = db_manager.get_user_organizations(user_id)
        orgs = user_orgs[skip:skip+limit]

    return [organization_to_response(org, db) for org in orgs]

@router.get("/organizations/{org_id}", response_model=OrganizationResponse)
async def get_organization(
    org_id: int,
    current_user: Dict[str, Any] = Depends(get_current_user_with_permissions),
    db: Session = Depends(get_db)
):
    """Get organization details."""
    org = db_manager.get_organization(org_id)
    if not org:
        raise HTTPException(status_code=404, detail="Organization not found")

    # Check permissions
    user_id = current_user["user_id"]
    permissions = current_user.get("permissions", set())

    # Allow if user is org admin, org member, or system admin
    if not (
        "admin:system" in permissions or
        "admin:users" in permissions or
        org.owner_id == user_id or
        any(user.id == user_id for user in org.users)
    ):
        raise HTTPException(status_code=403, detail="Access denied")

    return organization_to_response(org, db)

@router.put("/organizations/{org_id}", response_model=OrganizationResponse)
async def update_organization(
    org_id: int,
    org_update: OrganizationUpdate,
    current_user: Dict[str, Any] = Depends(get_current_user_with_permissions),
    db: Session = Depends(get_db)
):
    """Update organization."""
    org = db_manager.get_organization(org_id)
    if not org:
        raise HTTPException(status_code=404, detail="Organization not found")

    # Check permissions - org owner or org admin
    user_id = current_user["user_id"]
    permissions = current_user.get("permissions", set())

    if not (
        "admin:system" in permissions or
        "admin:users" in permissions or
        org.owner_id == user_id or
        "org:manage" in permissions
    ):
        raise HTTPException(status_code=403, detail="Insufficient permissions")

    # Update organization
    update_data = org_update.dict(exclude_unset=True)
    success = db_manager.update_organization(org_id, **update_data)

    if not success:
        raise HTTPException(status_code=500, detail="Failed to update organization")

    # Refresh and return
    org = db_manager.get_organization(org_id)
    return organization_to_response(org, db)

@router.delete("/organizations/{org_id}")
async def delete_organization(
    org_id: int,
    current_user: Dict[str, Any] = Depends(get_current_user_with_permissions),
    db: Session = Depends(get_db)
):
    """Delete organization."""
    org = db_manager.get_organization(org_id)
    if not org:
        raise HTTPException(status_code=404, detail="Organization not found")

    # Check permissions - only org owner or system admin
    user_id = current_user["user_id"]
    permissions = current_user.get("permissions", set())

    if not (
        "admin:system" in permissions or
        "admin:users" in permissions or
        org.owner_id == user_id
    ):
        raise HTTPException(status_code=403, detail="Insufficient permissions")

    success = db_manager.delete_organization(org_id)
    if not success:
        raise HTTPException(status_code=500, detail="Failed to delete organization")

    return {"message": "Organization deleted successfully"}

@router.post("/organizations/{org_id}/users/{user_id}")
async def add_user_to_organization(
    org_id: int,
    user_id: str,
    current_user: Dict[str, Any] = Depends(get_current_user_with_permissions),
    db: Session = Depends(get_db)
):
    """Add user to organization."""
    org = db_manager.get_organization(org_id)
    if not org:
        raise HTTPException(status_code=404, detail="Organization not found")

    user = db_manager.get_user(user_id)
    if not user:
        raise HTTPException(status_code=404, detail="User not found")

    # Check permissions
    current_user_id = current_user["user_id"]
    permissions = current_user.get("permissions", set())

    if not (
        "admin:system" in permissions or
        "admin:users" in permissions or
        org.owner_id == current_user_id or
        "org:member_manage" in permissions
    ):
        raise HTTPException(status_code=403, detail="Insufficient permissions")

    success = db_manager.add_user_to_organization(user_id, org_id)
    if not success:
        raise HTTPException(status_code=500, detail="Failed to add user to organization")

    return {"message": "User added to organization successfully"}

@router.delete("/organizations/{org_id}/users/{user_id}")
async def remove_user_from_organization(
    org_id: int,
    user_id: str,
    current_user: Dict[str, Any] = Depends(get_current_user_with_permissions),
    db: Session = Depends(get_db)
):
    """Remove user from organization."""
    org = db_manager.get_organization(org_id)
    if not org:
        raise HTTPException(status_code=404, detail="Organization not found")

    # Check permissions
    current_user_id = current_user["user_id"]
    permissions = current_user.get("permissions", set())

    if not (
        "admin:system" in permissions or
        "admin:users" in permissions or
        org.owner_id == current_user_id or
        "org:member_manage" in permissions
    ):
        raise HTTPException(status_code=403, detail="Insufficient permissions")

    success = db_manager.remove_user_from_organization(user_id)
    if not success:
        raise HTTPException(status_code=500, detail="Failed to remove user from organization")

    return {"message": "User removed from organization successfully"}

# Team endpoints
@router.post("/organizations/{org_id}/teams", response_model=TeamResponse)
async def create_team(
    org_id: int,
    team_data: TeamCreate,
    current_user: Dict[str, Any] = Depends(get_current_user_with_permissions),
    db: Session = Depends(get_db)
):
    """Create a new team in organization."""
    org = db_manager.get_organization(org_id)
    if not org:
        raise HTTPException(status_code=404, detail="Organization not found")

    # Check permissions
    user_id = current_user["user_id"]
    permissions = current_user.get("permissions", set())

    if not (
        "admin:system" in permissions or
        "admin:users" in permissions or
        org.owner_id == user_id or
        "org:manage" in permissions
    ):
        raise HTTPException(status_code=403, detail="Insufficient permissions")

    # Check if team name already exists in organization
    existing_team = db.query(Team).filter(
        Team.organization_id == org_id,
        Team.name == team_data.name
    ).first()
    if existing_team:
        raise HTTPException(status_code=400, detail="Team name already exists in organization")

    # Create team
    team_dict = team_data.dict()
    team_dict["organization_id"] = org_id
    team_dict["created_by"] = user_id

    team = db_manager.create_team(team_dict)

    return team_to_response(team, db)

@router.get("/organizations/{org_id}/teams", response_model=List[TeamResponse])
async def list_teams(
    org_id: int,
    skip: int = Query(0, ge=0),
    limit: int = Query(100, ge=1, le=1000),
    current_user: Dict[str, Any] = Depends(get_current_user_with_permissions),
    db: Session = Depends(get_db)
):
    """List teams in organization."""
    org = db_manager.get_organization(org_id)
    if not org:
        raise HTTPException(status_code=404, detail="Organization not found")

    # Check permissions - user must be in org or have admin access
    user_id = current_user["user_id"]
    permissions = current_user.get("permissions", set())

    if not (
        "admin:system" in permissions or
        "admin:users" in permissions or
        org.owner_id == user_id or
        any(user.id == user_id for user in org.users)
    ):
        raise HTTPException(status_code=403, detail="Access denied")

    teams = db_manager.get_teams_by_organization(org_id)[skip:skip+limit]

    return [team_to_response(team, db) for team in teams]

@router.get("/teams/{team_id}", response_model=TeamResponse)
async def get_team(
    team_id: int,
    current_user: Dict[str, Any] = Depends(get_current_user_with_permissions),
    db: Session = Depends(get_db)
):
    """Get team details."""
    team = db_manager.get_team(team_id)
    if not team:
        raise HTTPException(status_code=404, detail="Team not found")

    # Check permissions
    user_id = current_user["user_id"]
    permissions = current_user.get("permissions", set())

    if not (
        "admin:system" in permissions or
        "admin:users" in permissions or
        team.organization.owner_id == user_id or
        any(user.id == user_id for user in team.users) or
        any(user.id == user_id for user in team.organization.users)
    ):
        raise HTTPException(status_code=403, detail="Access denied")

    return team_to_response(team, db)

@router.put("/teams/{team_id}", response_model=TeamResponse)
async def update_team(
    team_id: int,
    team_update: TeamUpdate,
    current_user: Dict[str, Any] = Depends(get_current_user_with_permissions),
    db: Session = Depends(get_db)
):
    """Update team."""
    team = db_manager.get_team(team_id)
    if not team:
        raise HTTPException(status_code=404, detail="Team not found")

    # Check permissions
    user_id = current_user["user_id"]
    permissions = current_user.get("permissions", set())

    if not (
        "admin:system" in permissions or
        "admin:users" in permissions or
        team.organization.owner_id == user_id or
        team.lead_id == user_id or
        "org:manage" in permissions
    ):
        raise HTTPException(status_code=403, detail="Insufficient permissions")

    # Update team
    update_data = team_update.dict(exclude_unset=True)
    success = db_manager.update_team(team_id, **update_data)

    if not success:
        raise HTTPException(status_code=500, detail="Failed to update team")

    # Refresh and return
    team = db_manager.get_team(team_id)
    return team_to_response(team, db)

@router.delete("/teams/{team_id}")
async def delete_team(
    team_id: int,
    current_user: Dict[str, Any] = Depends(get_current_user_with_permissions),
    db: Session = Depends(get_db)
):
    """Delete team."""
    team = db_manager.get_team(team_id)
    if not team:
        raise HTTPException(status_code=404, detail="Team not found")

    # Check permissions
    user_id = current_user["user_id"]
    permissions = current_user.get("permissions", set())

    if not (
        "admin:system" in permissions or
        "admin:users" in permissions or
        team.organization.owner_id == user_id or
        "org:manage" in permissions
    ):
        raise HTTPException(status_code=403, detail="Insufficient permissions")

    success = db_manager.delete_team(team_id)
    if not success:
        raise HTTPException(status_code=500, detail="Failed to delete team")

    return {"message": "Team deleted successfully"}

@router.post("/teams/{team_id}/users/{user_id}")
async def add_user_to_team(
    team_id: int,
    user_id: str,
    current_user: Dict[str, Any] = Depends(get_current_user_with_permissions),
    db: Session = Depends(get_db)
):
    """Add user to team."""
    team = db_manager.get_team(team_id)
    if not team:
        raise HTTPException(status_code=404, detail="Team not found")

    user = db_manager.get_user(user_id)
    if not user:
        raise HTTPException(status_code=404, detail="User not found")

    # Check permissions
    current_user_id = current_user["user_id"]
    permissions = current_user.get("permissions", set())

    if not (
        "admin:system" in permissions or
        "admin:users" in permissions or
        team.organization.owner_id == current_user_id or
        team.lead_id == current_user_id or
        "org:member_manage" in permissions
    ):
        raise HTTPException(status_code=403, detail="Insufficient permissions")

    success = db_manager.add_user_to_team(user_id, team_id)
    if not success:
        raise HTTPException(status_code=500, detail="Failed to add user to team")

    return {"message": "User added to team successfully"}

@router.delete("/teams/{team_id}/users/{user_id}")
async def remove_user_from_team(
    team_id: int,
    user_id: str,
    current_user: Dict[str, Any] = Depends(get_current_user_with_permissions),
    db: Session = Depends(get_db)
):
    """Remove user from team."""
    team = db_manager.get_team(team_id)
    if not team:
        raise HTTPException(status_code=404, detail="Team not found")

    # Check permissions
    current_user_id = current_user["user_id"]
    permissions = current_user.get("permissions", set())

    if not (
        "admin:system" in permissions or
        "admin:users" in permissions or
        team.organization.owner_id == current_user_id or
        team.lead_id == current_user_id or
        "org:member_manage" in permissions
    ):
        raise HTTPException(status_code=403, detail="Insufficient permissions")

    success = db_manager.remove_user_from_team(user_id, team_id)
    if not success:
        raise HTTPException(status_code=500, detail="Failed to remove user from team")

    return {"message": "User removed from team successfully"}

@router.get("/teams/{team_id}/users", response_model=List[UserResponse])
async def get_team_users(
    team_id: int,
    current_user: Dict[str, Any] = Depends(get_current_user_with_permissions),
    db: Session = Depends(get_db)
):
    """Get users in a team."""
    team = db_manager.get_team(team_id)
    if not team:
        raise HTTPException(status_code=404, detail="Team not found")

    # Check permissions
    user_id = current_user["user_id"]
    permissions = current_user.get("permissions", set())

    if not (
        "admin:system" in permissions or
        "admin:users" in permissions or
        team.organization.owner_id == user_id or
        any(user.id == user_id for user in team.users) or
        any(user.id == user_id for user in team.organization.users)
    ):
        raise HTTPException(status_code=403, detail="Access denied")

    users = db_manager.get_team_users(team_id)

    return [
        UserResponse(
            id=user.id,
            email=user.email,
            username=user.username,
            name=user.name,
            avatar_url=user.avatar_url,
            provider=user.provider,
            is_active=user.is_active,
            created_at=user.created_at,
            last_login=user.last_login
        )
        for user in users
    ]
