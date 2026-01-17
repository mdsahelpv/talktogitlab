# Repository Access Control

Comprehensive fine-grained access control system for repositories in TalkToGitLab, ensuring users can only access repositories and perform operations they have permission for.

## Table of Contents

- [Overview](#overview)
- [Architecture](#architecture)
- [Permissions](#permissions)
- [Access Levels](#access-levels)
- [API Endpoints](#api-endpoints)
- [Integration](#integration)
- [Security Considerations](#security-considerations)
- [Usage Examples](#usage-examples)
- [Troubleshooting](#troubleshooting)

## Overview

The repository access control system provides enterprise-grade permission management for repositories, allowing organizations to control who can access, modify, and query their code repositories.

### Key Features

- **Fine-grained Permissions**: 7 distinct repository permissions
- **Access Levels**: 4 predefined permission sets (Viewer, Developer, Maintainer, Owner)
- **Expiration Support**: Time-limited permissions
- **Audit Logging**: Complete audit trail of all access attempts
- **Flexible Rules**: Support for complex access rules and policies
- **Multi-tenancy**: Organization and repository-scoped permissions

### Security Benefits

- **Least Privilege**: Users only get minimum required permissions
- **Access Control**: Repository-level isolation between teams/organizations
- **Audit Compliance**: Full logging of all repository access
- **Data Protection**: Prevents unauthorized code access
- **Compliance**: Supports GDPR, SOX, and other compliance requirements

## Architecture

### Components

```
┌─────────────────┐    ┌─────────────────┐    ┌─────────────────┐
│   FastAPI       │    │ RepositoryACL   │    │   Database      │
│   Endpoints     │◄──►│   Manager       │◄──►│   (Permissions) │
│                 │    │                 │    │                 │
└─────────────────┘    └─────────────────┘    └─────────────────┘
         │                       │                       │
         ▼                       ▼                       ▼
┌─────────────────┐    ┌─────────────────┐    ┌─────────────────┐
│  RBAC System    │    │  Decorators     │    │   Audit Log     │
│  Integration    │◄──►│  (@require_*)  │◄──►│                 │
│                 │    │                 │    │                 │
└─────────────────┘    └─────────────────┘    └─────────────────┘
```

### Database Schema

#### Repository Permissions
```sql
CREATE TABLE repository_permissions (
    id SERIAL PRIMARY KEY,
    repository_id VARCHAR(255) NOT NULL,
    user_id VARCHAR(255) NOT NULL,
    organization_id INTEGER,
    permission VARCHAR(100) NOT NULL,
    granted_by VARCHAR(255) NOT NULL,
    granted_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    expires_at TIMESTAMP,
    conditions JSONB,
    is_inherited BOOLEAN DEFAULT FALSE,
    source_type VARCHAR(50),  -- "direct", "team", "organization", "role"
    source_id VARCHAR(255)    -- Reference to source
);
```

#### Repository Access Rules
```sql
CREATE TABLE repository_access_rules (
    id SERIAL PRIMARY KEY,
    repository_id VARCHAR(255) NOT NULL,
    organization_id INTEGER,
    rule_name VARCHAR(255) NOT NULL,
    rule_type VARCHAR(50) NOT NULL,  -- "allow", "deny", "conditional"
    conditions JSONB NOT NULL,
    applies_to_users JSONB,
    applies_to_teams JSONB,
    applies_to_roles JSONB,
    priority INTEGER DEFAULT 0,
    is_active BOOLEAN DEFAULT TRUE,
    created_by VARCHAR(255) NOT NULL,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);
```

## Permissions

### Repository Permissions

| Permission | Description | Use Case |
|------------|-------------|----------|
| `repo:read` | Read repository contents | View code, documentation |
| `repo:write` | Modify repository | Push commits, create branches |
| `repo:admin` | Administrative operations | Settings, user management |
| `repo:delete` | Delete repository | Repository removal |
| `repo:query` | Query repository | AI code queries |
| `repo:index` | Manage indexing | Re-index, update metadata |
| `repo:manage_webhooks` | Webhook management | CI/CD integrations |

### Permission Scopes

- **Direct Permissions**: Explicitly granted to individual users
- **Team Permissions**: Inherited from team membership
- **Organization Permissions**: Organization-wide access
- **Role-based Permissions**: Granted through RBAC roles

## Access Levels

### Predefined Access Levels

#### Viewer
- **Permissions**: `repo:read`, `repo:query`
- **Use Case**: Code review, documentation access, AI queries
- **Examples**: Auditors, stakeholders, external consultants

#### Developer
- **Permissions**: `repo:read`, `repo:write`, `repo:query`, `repo:index`, `repo:manage_webhooks`
- **Use Case**: Full development workflow
- **Examples**: Software developers, DevOps engineers

#### Maintainer
- **Permissions**: All Developer permissions + `repo:admin`
- **Use Case**: Repository administration and team management
- **Examples**: Tech leads, senior developers

#### Owner
- **Permissions**: All permissions including `repo:delete`
- **Use Case**: Complete repository control
- **Examples**: Project owners, administrators

### Custom Access Levels

Organizations can create custom access levels by combining specific permissions:

```python
# Example: Read-only with query access
custom_permissions = [RepoPermission.READ, RepoPermission.QUERY]

# Example: CI/CD bot permissions
ci_permissions = [RepoPermission.READ, RepoPermission.INDEX, RepoPermission.MANAGE_WEBHOOKS]
```

## API Endpoints

### Permission Management

#### Grant Permission
```http
POST /api/v1/repo-permissions/{repository_id}/permissions
Authorization: Bearer token
Content-Type: application/json

{
  "user_id": "user123",
  "permission": "repo:read",
  "expires_at": "2024-12-31T23:59:59Z"
}
```

#### Revoke Permission
```http
DELETE /api/v1/repo-permissions/{repository_id}/permissions/{user_id}/{permission}
Authorization: Bearer token
```

#### Grant Access Level
```http
POST /api/v1/repo-permissions/{repository_id}/access-levels
Authorization: Bearer token
Content-Type: application/json

{
  "user_id": "user123",
  "access_level": "developer",
  "expires_at": "2024-12-31T23:59:59Z"
}
```

### Permission Queries

#### Get Repository Permissions
```http
GET /api/v1/repo-permissions/{repository_id}/permissions
Authorization: Bearer token

Query Parameters:
- user_id: Filter by specific user
- permission: Filter by permission type
```

#### Get Repository Users
```http
GET /api/v1/repo-permissions/{repository_id}/users
Authorization: Bearer token
```

#### Get Permission Summary
```http
GET /api/v1/repo-permissions/{repository_id}/access-summary
Authorization: Bearer token
```

#### Get My Permissions
```http
GET /api/v1/repo-permissions/{repository_id}/my-permissions
Authorization: Bearer token
```

### Access Rules

#### Create Access Rule
```http
POST /api/v1/repo-permissions/{repository_id}/access-rules
Authorization: Bearer token
Content-Type: application/json

{
  "rule_name": "developer_access",
  "rule_type": "allow",
  "conditions": {"department": "engineering"},
  "applies_to_roles": ["developer"],
  "priority": 10
}
```

## Integration

### FastAPI Integration

#### Decorator Usage
```python
from app.repo_access_control import require_repo_permission, RepoPermission

@app.post("/api/v1/repos/{repo_id}/query")
@require_repo_permission(RepoPermission.QUERY)
async def query_repository(repo_id: str, request: QueryRequest):
    # Endpoint implementation
    pass

@app.delete("/api/v1/repos/{repo_id}")
@require_repo_permission(RepoPermission.DELETE)
async def delete_repository(repo_id: str):
    # Endpoint implementation
    pass
```

#### Dependency Injection
```python
from app.repo_access_control import get_current_user_with_repo_permissions

@app.get("/api/v1/repos/{repo_id}/info")
async def get_repo_info(
    repo_id: str,
    repo_permissions = Depends(get_current_user_with_repo_permissions)
):
    # Access repo_permissions in endpoint
    can_read = RepoPermission.READ in repo_permissions["repo_permissions"]
    return {"can_read": can_read}
```

### RBAC Integration

The repository access control system integrates with the existing RBAC system:

```python
# Repository permissions are checked in addition to global RBAC permissions
# Global admin permissions don't automatically grant repository access
# Each repository permission must be explicitly granted
```

### Audit Integration

All repository access attempts are logged:

```python
# Automatic audit logging for permission checks
acl.audit_access(repo_id, user_id, "access_granted", "endpoint:query_repository", True)
acl.audit_access(repo_id, user_id, "access_denied", "endpoint:delete_repository", False)
```

## Security Considerations

### Authentication Requirements

- All repository operations require authenticated users
- JWT tokens must be valid and unexpired
- Multi-factor authentication recommended for sensitive operations

### Authorization Checks

- Permission checks performed on every repository operation
- No caching of permissions (real-time validation)
- Failed checks immediately logged and blocked

### Data Isolation

- Repository permissions are strictly scoped
- No cross-repository permission inheritance (unless explicitly configured)
- Organization boundaries enforced

### Audit Logging

- All permission grants/revokes logged
- All access attempts (successful/failed) logged
- Audit logs retained for compliance (7+ years)

## Usage Examples

### Basic Permission Management

#### Grant Developer Access
```python
from app.repo_access_control import get_repository_acl, RepoAccessLevel

acl = get_repository_acl()

# Grant developer access level
success = acl.grant_access_level(
    repository_id="my-org/my-repo",
    user_id="developer@example.com",
    access_level=RepoAccessLevel.DEVELOPER,
    granted_by="admin@example.com"
)
```

#### Check User Permissions
```python
from app.repo_access_control import can_access_repository, RepoPermission

# Check if user can query the repository
can_query = can_access_repository(
    user_id="user@example.com",
    repository_id="my-org/my-repo",
    required_permission=RepoPermission.QUERY
)

if can_query:
    # Perform query operation
    pass
```

#### Bulk Permission Operations
```python
# Grant permissions to multiple users
users = ["user1@example.com", "user2@example.com", "user3@example.com"]

for user_id in users:
    acl.grant_access_level(
        repository_id="my-org/my-repo",
        user_id=user_id,
        access_level=RepoAccessLevel.VIEWER,
        granted_by="admin@example.com"
    )
```

### Advanced Access Rules

#### Department-Based Access
```python
# Create rule allowing engineering department access
acl.create_access_rule(
    repository_id="my-org/backend-repo",
    rule_name="engineering_access",
    rule_type="allow",
    conditions={"department": "engineering"},
    applies_to_users=None,  # Applies to all users
    applies_to_roles=["developer", "maintainer"],
    priority=10
)
```

#### Time-Based Access
```python
# Grant temporary access for code review
from datetime import datetime, timedelta

expires_at = datetime.utcnow() + timedelta(days=7)

acl.grant_permission(
    repository_id="my-org/feature-repo",
    user_id="reviewer@example.com",
    permission=RepoPermission.READ,
    granted_by="admin@example.com",
    expires_at=expires_at
)
```

### Integration with Repository Operations

#### Protected Repository Query
```python
@app.post("/api/v1/repos/{repo_id}/query")
@require_repo_permission(RepoPermission.QUERY)
async def query_repository(
    repo_id: str,
    request: QueryRequest,
    current_user: dict = Depends(get_current_user)
):
    # User has QUERY permission for this repository
    result = await rag_pipeline.query_repository(
        query=request.query,
        repo_id=repo_id
    )
    return result
```

#### Administrative Operations
```python
@app.post("/api/v1/repos/{repo_id}/reindex")
@require_repo_permission(RepoPermission.ADMIN)
async def reindex_repository(repo_id: str):
    # User has ADMIN permission for this repository
    await indexing_service.reindex_repository(repo_id)
    return {"message": "Re-indexing initiated"}
```

## Troubleshooting

### Common Issues

#### Permission Denied Errors
```bash
# Error: "Access denied. Required repository permission: repo:query"

# Solutions:
# 1. Check if user has the required permission
# 2. Verify repository ID is correct
# 3. Check if permission has expired
# 4. Review audit logs for access attempts
```

#### Permission Not Granted
```bash
# User reports they can't access repository

# Debugging steps:
# 1. Check current permissions: GET /api/v1/repo-permissions/{repo_id}/my-permissions
# 2. Verify repository exists and user has access to organization
# 3. Check audit logs for permission grants
# 4. Review access rules that might apply
```

#### Performance Issues
```bash
# Slow permission checks

# Solutions:
# 1. Add database indexes on frequently queried columns
# 2. Implement permission caching for high-traffic endpoints
# 3. Review and optimize complex access rules
# 4. Monitor database query performance
```

### Debugging Tools

#### Check User Permissions
```bash
# Get user's permissions for a repository
curl -H "Authorization: Bearer <token>" \
  http://localhost:8000/api/v1/repo-permissions/my-org/my-repo/my-permissions
```

#### View Repository Users
```bash
# List all users with permissions for a repository
curl -H "Authorization: Bearer <token>" \
  http://localhost:8000/api/v1/repo-permissions/my-org/my-repo/users
```

#### Audit Log Review
```bash
# Check audit logs for permission-related events
curl -H "Authorization: Bearer <token>" \
  "http://localhost:8000/api/v1/audit/logs?operation=repo.access&resource_type=repository"
```

#### Permission Testing
```python
# Test permission checking programmatically
from app.repo_access_control import get_repository_acl

acl = get_repository_acl()
has_permission = acl.check_permission("my-repo", "user@example.com", RepoPermission.READ)
print(f"User has permission: {has_permission}")
```

### Best Practices

#### Permission Management
- Grant minimum required permissions (principle of least privilege)
- Use access levels for common permission sets
- Regularly audit and revoke unused permissions
- Set appropriate expiration dates for temporary access

#### Security
- Enable audit logging for all repository operations
- Regularly rotate encryption keys (if used with encrypted repositories)
- Monitor for suspicious access patterns
- Implement rate limiting for permission checks

#### Performance
- Use database indexes for permission queries
- Implement caching for frequently accessed permissions
- Batch permission checks when possible
- Monitor and optimize slow permission queries

---

*Repository access control provides enterprise-grade security for code repositories while maintaining usability and performance. Regular audits and proper permission management are essential for maintaining security.*
