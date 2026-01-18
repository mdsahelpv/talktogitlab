from fastapi import FastAPI, Request, Response
from starlette.middleware.base import BaseHTTPMiddleware
from .config import settings
from .routers import auth, repos, models, query, webhooks, scheduler, analysis, graph, enterprise_auth, audit, rbac, organizations, compliance, repo_permissions, onboarding
from .scheduler import start_sync_scheduler, stop_sync_scheduler
from .database import create_tables, get_db
from .audit import audit_manager, current_user_context
from .rbac import rbac_manager
from contextlib import asynccontextmanager
from datetime import datetime

@asynccontextmanager
async def lifespan(app: FastAPI):
    # Startup
    try:
        create_tables()  # Create database tables
    except Exception as e:
        print(f"WARNING: Database connection failed. Application will start but may not function correctly. Error: {e}")
    
    try:
        await start_sync_scheduler()
    except Exception as e:
         print(f"WARNING: Scheduler failed to start. Error: {e}")
    yield
    # Shutdown
    await stop_sync_scheduler()

app = FastAPI(
    title=settings.app_name,
    description="Backend API for AI-powered code intelligence and RAG",
    version="1.0.0",
    debug=settings.debug,
    lifespan=lifespan
)

app.include_router(auth.router, prefix=f"{settings.api_v1_prefix}/auth", tags=["auth"])
app.include_router(enterprise_auth.router, prefix=f"{settings.api_v1_prefix}/auth", tags=["enterprise_auth"])
app.include_router(repos.router, prefix=f"{settings.api_v1_prefix}/repos", tags=["repos"])
app.include_router(models.router, prefix=f"{settings.api_v1_prefix}/models", tags=["models"])
app.include_router(query.router, prefix=f"{settings.api_v1_prefix}/query", tags=["query"])
app.include_router(webhooks.router, prefix=f"{settings.api_v1_prefix}/webhooks", tags=["webhooks"])
app.include_router(scheduler.router, prefix=f"{settings.api_v1_prefix}/scheduler", tags=["scheduler"])
app.include_router(analysis.router, prefix=f"{settings.api_v1_prefix}/analysis", tags=["analysis"])
app.include_router(graph.router, prefix=f"{settings.api_v1_prefix}", tags=["graph"])
app.include_router(audit.router, prefix=f"{settings.api_v1_prefix}/audit", tags=["audit"])
app.include_router(rbac.router, prefix=f"{settings.api_v1_prefix}/rbac", tags=["rbac"])
app.include_router(organizations.router, prefix=f"{settings.api_v1_prefix}", tags=["organizations"])
app.include_router(compliance.router, prefix=f"{settings.api_v1_prefix}/compliance", tags=["compliance"])
app.include_router(repo_permissions.router, tags=["repo_permissions"])
app.include_router(onboarding.router, tags=["onboarding"])


class AuditMiddleware(BaseHTTPMiddleware):
    """Middleware for automatic audit logging of all requests."""

    async def dispatch(self, request: Request, call_next):
        start_time = datetime.utcnow()

        # Extract user from authorization header if present
        auth_header = request.headers.get("authorization")
        if auth_header and auth_header.startswith("Bearer "):
            try:
                token = auth_header.split(" ")[1]
                payload = audit_manager.verify_token(token)
                if payload:
                    # Set user context for logging
                    current_user_context.set({
                        "username": payload.get("sub"),
                        "name": payload.get("name"),
                        "email": payload.get("email"),
                        "provider": payload.get("provider"),
                        "groups": payload.get("groups", [])
                    })
            except:
                pass  # Invalid token, continue without user context

        # Process the request
        response = await call_next(request)

        # Log the operation
        try:
            # Determine operation type from path
            path = str(request.url.path)
            method = request.method

            # Skip logging for health checks and static files
            if path in ["/health", "/"] or path.startswith("/static"):
                return response

            # Map HTTP methods to actions
            action_map = {
                "GET": "read",
                "POST": "create",
                "PUT": "update",
                "DELETE": "delete",
                "PATCH": "update"
            }
            action = action_map.get(method, "access")

            # Extract operation and resource info
            operation, resource_type, resource_id = self._extract_operation_info(path, method)

            # Log the request/response
            audit_manager.log_request_response(
                operation=operation,
                action=action,
                request=request,
                response=response,
                start_time=start_time,
                resource_type=resource_type,
                resource_id=resource_id,
                severity="info" if response.status_code < 400 else "warning" if response.status_code < 500 else "error",
                error_message=None if response.status_code < 400 else f"HTTP {response.status_code}"
            )

        except Exception as e:
            # Don't fail the request if audit logging fails
            print(f"Audit logging error: {e}")

        finally:
            # Clear user context
            current_user_context.set(None)

        return response

    def _extract_operation_info(self, path: str, method: str) -> tuple[str, str, str]:
        """Extract operation, resource type, and resource ID from request path."""
        parts = path.strip("/").split("/")
        api_prefix = f"{settings.api_v1_prefix.strip('/')}"

        if not parts or parts[0] != api_prefix:
            return "api.access", "unknown", ""

        # Remove API prefix
        parts = parts[1:]

        if not parts:
            return "api.access", "unknown", ""

        # Map common patterns
        resource_map = {
            "repos": "repository",
            "models": "model",
            "query": "query",
            "analysis": "analysis",
            "graph": "graph",
            "auth": "auth",
            "audit": "audit",
            "organizations": "organization",
            "teams": "team",
            "compliance": "compliance"
        }

        operation = parts[0]
        resource_type = resource_map.get(operation, operation)

        # Extract resource ID if present
        resource_id = ""
        if len(parts) > 1:
            # Look for UUIDs or common ID patterns
            for part in parts[1:]:
                if len(part) > 10 and "-" in part:  # Likely a UUID
                    resource_id = part
                    break
                elif part not in ["connect", "search", "stats", "analytics", "query", "summary"]:
                    resource_id = part
                    break

        return f"{operation}.{method.lower()}", resource_type, resource_id


# Add audit middleware
app.add_middleware(AuditMiddleware)

@app.get("/")
async def root():
    return {"message": "AI Code Intelligence Platform API"}

@app.get("/health")
async def health_check():
    return {"status": "healthy"}
