from fastapi import APIRouter, HTTPException, Depends, Request, Form
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from typing import Dict, Any, Optional
from pydantic import BaseModel
import jwt

from ..auth_providers import auth_manager
from ..config import settings

router = APIRouter()
security = HTTPBearer()

class LoginRequest(BaseModel):
    provider: str
    username: Optional[str] = None
    password: Optional[str] = None
    access_token: Optional[str] = None

class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: Dict[str, Any]

@router.get("/providers")
async def get_available_providers():
    """Get list of available authentication providers."""
    return {"providers": auth_manager.get_available_providers()}

@router.post("/login", response_model=TokenResponse)
async def login(request: LoginRequest):
    """Authenticate user and return JWT token."""
    try:
        credentials = {}

        if request.username and request.password:
            credentials = {
                "username": request.username,
                "password": request.password
            }
        elif request.access_token:
            credentials = {
                "access_token": request.access_token
            }

        user_info = await auth_manager.authenticate(request.provider, credentials)

        if not user_info:
            raise HTTPException(
                status_code=401,
                detail="Authentication failed"
            )

        # Create JWT token
        token = auth_manager.create_token(user_info)

        return TokenResponse(
            access_token=token,
            user=user_info
        )

    except Exception as e:
        raise HTTPException(
            status_code=500,
            detail=f"Authentication error: {str(e)}"
        )

@router.get("/saml/login")
async def saml_login(request: Request):
    """Initiate SAML authentication."""
    try:
        saml_provider = auth_manager.get_provider("saml")
        if not saml_provider:
            raise HTTPException(status_code=404, detail="SAML provider not configured")

        # Prepare request data for SAML
        request_data = {
            "http_host": request.headers.get("host", ""),
            "server_port": request.url.port,
            "script_name": request.url.path,
            "get_data": dict(request.query_params),
            "post_data": {},
            "https": request.url.scheme == "https"
        }

        result = await saml_provider.authenticate({"request": request_data})

        if not result or "redirect_url" not in result:
            raise HTTPException(status_code=500, detail="SAML initiation failed")

        return {"redirect_url": result["redirect_url"]}

    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"SAML login error: {str(e)}")

@router.post("/saml/acs")
async def saml_acs(request: Request):
    """SAML Assertion Consumer Service."""
    try:
        saml_provider = auth_manager.get_provider("saml")
        if not saml_provider:
            raise HTTPException(status_code=404, detail="SAML provider not configured")

        user_info = await saml_provider.process_saml_response(request)

        if not user_info:
            raise HTTPException(status_code=401, detail="SAML authentication failed")

        # Create JWT token
        token = auth_manager.create_token(user_info)

        return TokenResponse(
            access_token=token,
            user=user_info
        )

    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"SAML ACS error: {str(e)}")

@router.get("/verify")
async def verify_token(credentials: HTTPAuthorizationCredentials = Depends(security)):
    """Verify JWT token and return user information."""
    try:
        token = credentials.credentials
        payload = auth_manager.verify_token(token)

        if not payload:
            raise HTTPException(status_code=401, detail="Invalid or expired token")

        return {
            "valid": True,
            "user": {
                "username": payload.get("sub"),
                "name": payload.get("name"),
                "email": payload.get("email"),
                "provider": payload.get("provider"),
                "groups": payload.get("groups", [])
            }
        }

    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Token verification error: {str(e)}")

@router.post("/refresh")
async def refresh_token(credentials: HTTPAuthorizationCredentials = Depends(security)):
    """Refresh JWT token."""
    try:
        token = credentials.credentials
        payload = auth_manager.verify_token(token)

        if not payload:
            raise HTTPException(status_code=401, detail="Invalid token")

        # Create new token with fresh expiry
        new_token = auth_manager.create_token({
            "username": payload.get("sub"),
            "name": payload.get("name"),
            "email": payload.get("email"),
            "provider": payload.get("provider"),
            "groups": payload.get("groups", [])
        })

        return {"access_token": new_token, "token_type": "bearer"}

    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Token refresh error: {str(e)}")

@router.get("/user/profile")
async def get_user_profile(credentials: HTTPAuthorizationCredentials = Depends(security)):
    """Get detailed user profile information."""
    try:
        token = credentials.credentials
        payload = auth_manager.verify_token(token)

        if not payload:
            raise HTTPException(status_code=401, detail="Invalid token")

        return {
            "username": payload.get("sub"),
            "name": payload.get("name"),
            "email": payload.get("email"),
            "provider": payload.get("provider"),
            "groups": payload.get("groups", []),
            "iat": payload.get("iat"),
            "exp": payload.get("exp")
        }

    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Profile retrieval error: {str(e)}")

# Middleware dependency for protecting endpoints
async def get_current_user(credentials: HTTPAuthorizationCredentials = Depends(security)) -> Dict[str, Any]:
    """Dependency to get current authenticated user."""
    token = credentials.credentials
    payload = auth_manager.verify_token(token)

    if not payload:
        raise HTTPException(status_code=401, detail="Invalid authentication")

    return {
        "username": payload.get("sub"),
        "name": payload.get("name"),
        "email": payload.get("email"),
        "provider": payload.get("provider"),
        "groups": payload.get("groups", [])
    }

# Helper function to check if user has required groups/roles
def require_groups(required_groups: list):
    """Decorator factory to require specific groups."""
    def decorator(func):
        async def wrapper(*args, **kwargs):
            # Extract user from kwargs (injected by FastAPI dependency)
            user = kwargs.get("current_user")
            if not user:
                raise HTTPException(status_code=401, detail="Authentication required")

            user_groups = set(user.get("groups", []))
            if not any(group in user_groups for group in required_groups):
                raise HTTPException(
                    status_code=403,
                    detail=f"Access denied. Required groups: {required_groups}"
                )

            return await func(*args, **kwargs)
        return wrapper
    return decorator
