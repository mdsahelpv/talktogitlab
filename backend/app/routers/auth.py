from fastapi import APIRouter, HTTPException, Depends
from fastapi.responses import RedirectResponse
from authlib.integrations.base_client import OAuthError
from httpx_oauth.clients.github import GitHubOAuth2
try:
    from httpx_oauth.clients.gitlab import GitLabOAuth2
except ImportError:
    GitLabOAuth2 = None

from ..config import settings
from ..auth import github_oauth, gitlab_oauth

router = APIRouter()

github_client = GitHubOAuth2(
    client_id=settings.github_client_id,
    client_secret=settings.github_client_secret
)

if GitLabOAuth2:
    gitlab_client = GitLabOAuth2(
        client_id=settings.gitlab_client_id,
        client_secret=settings.gitlab_client_secret
    )
else:
    gitlab_client = None

@router.get("/github/login")
async def github_login():
    authorization_url = await github_client.get_authorization_url(
        redirect_uri=f"{settings.api_v1_prefix}/auth/github/callback"
    )
    return {"authorization_url": authorization_url}

@router.get("/github/callback")
async def github_callback(code: str):
    try:
        token = await github_client.get_access_token(code)
        user_info = await github_oauth.get_user_info(token["access_token"])
        return {"access_token": token["access_token"], "user": user_info}
    except OAuthError as error:
        raise HTTPException(status_code=400, detail=error.description)

@router.get("/gitlab/login")
async def gitlab_login():
    if not gitlab_client:
        raise HTTPException(status_code=501, detail="GitLab authentication not available")
    authorization_url = await gitlab_client.get_authorization_url(
        redirect_uri=f"{settings.api_v1_prefix}/auth/gitlab/callback"
    )
    return {"authorization_url": authorization_url}

@router.get("/gitlab/callback")
async def gitlab_callback(code: str):
    if not gitlab_client:
        raise HTTPException(status_code=501, detail="GitLab authentication not available")
    try:
        token = await gitlab_client.get_access_token(code)
        user_info = await gitlab_oauth.get_user_info(token["access_token"])
        return {"access_token": token["access_token"], "user": user_info}
    except OAuthError as error:
        raise HTTPException(status_code=400, detail=error.description)

@router.get("/github/repos")
async def get_github_repos(access_token: str):
    repos = await github_oauth.get_user_repos(access_token)
    return {"repos": repos}

@router.get("/gitlab/repos")
async def get_gitlab_repos(access_token: str):
    repos = await gitlab_oauth.get_user_repos(access_token)
    return {"repos": repos}
