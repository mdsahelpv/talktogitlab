from fastapi import APIRouter, HTTPException, Depends
from pydantic import BaseModel
from typing import Optional
from ..repo_access_control import require_repo_permission, RepoPermission, RepoAccessLevel
from ..rbac import require_permission

router = APIRouter()

class RepoConnectRequest(BaseModel):
    provider: str  # "github" or "gitlab"
    repo_id: str  # GitHub: owner/repo, GitLab: project_id or namespace/project
    access_token: str

class RepoResponse(BaseModel):
    id: str
    provider: str
    repo_id: str
    status: str
    message: str

@router.post("/connect", response_model=RepoResponse)
async def connect_repository(request: RepoConnectRequest):
    """
    Connect a repository for indexing and analysis.
    This endpoint initiates the repository ingestion process.
    """
    try:
        # TODO: Validate access token and repository access
        # TODO: Store repository metadata in database
        # TODO: Trigger repository cloning and indexing

        repo_id = f"{request.provider}_{request.repo_id}"

        # For now, just return success
        return RepoResponse(
            id=repo_id,
            provider=request.provider,
            repo_id=request.repo_id,
            status="connected",
            message=f"Repository {request.repo_id} connected successfully. Indexing will begin shortly."
        )

    except Exception as e:
        raise HTTPException(status_code=400, detail=f"Failed to connect repository: {str(e)}")

@router.get("/")
async def list_repositories():
    """
    List connected repositories.
    """
    # TODO: Retrieve from database
    return {"repositories": []}

@router.delete("/{repo_id}")
async def disconnect_repository(repo_id: str):
    """
    Disconnect a repository.
    """
    # TODO: Remove from database and cleanup
    return {"message": f"Repository {repo_id} disconnected successfully"}
