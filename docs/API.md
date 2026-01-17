# TalkToGitLab API Documentation

Comprehensive API documentation for the TalkToGitLab AI Code Intelligence Platform.

## Table of Contents

- [Authentication](#authentication)
- [Repository Management](#repository-management)
- [Code Query Interface](#code-query-interface)
- [Organization Management](#organization-management)
- [Team Management](#team-management)
- [Compliance & Data Management](#compliance--data-management)
- [Audit & Monitoring](#audit--monitoring)
- [System Administration](#system-administration)

## Base URL

```
Production: https://api.example.com/api/v1
Development: http://localhost:8000/api/v1
```

## Authentication

All API endpoints require authentication unless otherwise specified. The platform supports multiple authentication methods.

### OAuth 2.0 Authentication

#### GitHub OAuth

```http
POST /auth/github/login
```

**Request Body:**
```json
{
  "code": "github_oauth_code",
  "state": "optional_state"
}
```

**Response:**
```json
{
  "access_token": "jwt_token_here",
  "token_type": "bearer",
  "user": {
    "id": "github_user_id",
    "username": "github_username",
    "email": "user@example.com",
    "name": "User Name",
    "provider": "github"
  }
}
```

#### GitLab OAuth

```http
POST /auth/gitlab/login
```

**Request Body:**
```json
{
  "code": "gitlab_oauth_code",
  "state": "optional_state"
}
```

### Enterprise Authentication

#### LDAP/SAML Authentication

```http
POST /auth/enterprise/login
```

**Request Body:**
```json
{
  "provider": "ldap",
  "username": "user@company.com",
  "password": "user_password"
}
```

**Response:**
```json
{
  "access_token": "jwt_token_here",
  "token_type": "bearer",
  "user": {
    "username": "user@company.com",
    "name": "User Name",
    "email": "user@company.com",
    "provider": "ldap",
    "groups": ["developers", "admins"]
  }
}
```

### JWT Token Usage

Include the JWT token in the Authorization header for all authenticated requests:

```
Authorization: Bearer your_jwt_token_here
```

### Token Refresh

```http
POST /auth/refresh
Authorization: Bearer expired_token

Response:
{
  "access_token": "new_jwt_token",
  "token_type": "bearer"
}
```

## Repository Management

### Connect Repository

Index a new repository for code intelligence.

```http
POST /repos/connect
Authorization: Bearer token
```

**Request Body:**
```json
{
  "provider": "github|gitlab",
  "owner": "repository_owner",
  "name": "repository_name",
  "branch": "main",
  "private": false,
  "access_token": "optional_personal_access_token"
}
```

**Response:**
```json
{
  "repo_id": "owner/repo-name",
  "status": "indexing_started",
  "job_id": "index_job_uuid",
  "estimated_time": "300 seconds"
}
```

### List Repositories

Get all repositories accessible to the user.

```http
GET /repos
Authorization: Bearer token
```

**Query Parameters:**
- `skip` (integer): Number of repositories to skip (default: 0)
- `limit` (integer): Maximum number of repositories to return (default: 50)
- `status` (string): Filter by indexing status (indexed, indexing, failed)

**Response:**
```json
{
  "repositories": [
    {
      "repo_id": "owner/repo-name",
      "provider": "github",
      "owner": "owner",
      "name": "repo-name",
      "branch": "main",
      "is_indexed": true,
      "last_indexed_at": "2024-01-15T10:30:00Z",
      "total_files": 1250,
      "total_chunks": 15420,
      "languages": {
        "python": 0.65,
        "javascript": 0.25,
        "sql": 0.10
      },
      "project_type": "backend"
    }
  ],
  "total": 1,
  "skip": 0,
  "limit": 50
}
```

### Get Repository Details

Get detailed information about a specific repository.

```http
GET /repos/{repo_id}
Authorization: Bearer token
```

**Response:**
```json
{
  "repo_id": "owner/repo-name",
  "provider": "github",
  "owner": "owner",
  "name": "repo-name",
  "description": "Repository description",
  "url": "https://github.com/owner/repo-name",
  "branch": "main",
  "is_private": false,
  "is_indexed": true,
  "last_indexed_at": "2024-01-15T10:30:00Z",
  "last_commit": "abc123...",
  "statistics": {
    "total_files": 1250,
    "total_lines": 45678,
    "total_chunks": 15420,
    "languages": {
      "python": {"files": 800, "lines": 29876},
      "javascript": {"files": 312, "lines": 11234},
      "sql": {"files": 138, "lines": 4568}
    }
  },
  "architecture_summary": "This is a Django-based backend API...",
  "entry_points": ["manage.py", "wsgi.py"],
  "key_modules": ["api/", "models/", "services/"],
  "dependencies": {
    "django": "4.2.1",
    "djangorestframework": "3.14.0"
  }
}
```

### Update Repository

Update repository settings or trigger re-indexing.

```http
PUT /repos/{repo_id}
Authorization: Bearer token
```

**Request Body:**
```json
{
  "branch": "develop",
  "force_reindex": true,
  "settings": {
    "exclude_patterns": ["*.log", "node_modules/"],
    "max_file_size": 1048576
  }
}
```

### Delete Repository

Remove a repository and all its indexed data.

```http
DELETE /repos/{repo_id}
Authorization: Bearer token
```

**Response:**
```json
{
  "message": "Repository deletion initiated",
  "job_id": "cleanup_job_uuid"
}
```

## Code Query Interface

### Natural Language Query

Ask questions about code in natural language.

```http
POST /query
Authorization: Bearer token
```

**Request Body:**
```json
{
  "question": "How does the authentication system work?",
  "repo_id": "owner/repo-name",
  "context": "optional additional context",
  "conversation_id": "optional_conversation_uuid",
  "max_results": 10,
  "include_sources": true
}
```

**Response:**
```json
{
  "query_id": "query_uuid",
  "question": "How does the authentication system work?",
  "answer": "The authentication system uses JWT tokens...",
  "confidence": 0.92,
  "sources": [
    {
      "file_path": "auth/models.py",
      "chunk_id": "chunk_uuid",
      "relevance_score": 0.95,
      "content": "class User(models.Model):...",
      "line_start": 15,
      "line_end": 35
    }
  ],
  "conversation_id": "conversation_uuid",
  "processing_time_ms": 1250,
  "model_used": "deepseek-coder-6.7b",
  "tokens_used": 1250
}
```

### Multi-Repository Query

Query across multiple repositories.

```http
POST /query/multi
Authorization: Bearer token
```

**Request Body:**
```json
{
  "question": "How do we handle database connections across services?",
  "repo_ids": ["org/api-service", "org/user-service", "org/data-service"],
  "organization_id": "org_uuid",
  "max_results_per_repo": 5
}
```

### Query History

Get user's query history.

```http
GET /query/history
Authorization: Bearer token
```

**Query Parameters:**
- `skip` (integer): Number of queries to skip
- `limit` (integer): Maximum number of queries to return
- `repo_id` (string): Filter by repository
- `start_date` (string): Filter queries after this date (ISO 8601)
- `end_date` (string): Filter queries before this date (ISO 8601)

**Response:**
```json
{
  "queries": [
    {
      "query_id": "query_uuid",
      "question": "How does authentication work?",
      "repo_id": "owner/repo-name",
      "timestamp": "2024-01-15T10:30:00Z",
      "response_quality": 0.88,
      "helpful": true
    }
  ],
  "total": 1
}
```

## Organization Management

### Create Organization

Create a new organization.

```http
POST /organizations
Authorization: Bearer token
```

**Request Body:**
```json
{
  "name": "my-company",
  "display_name": "My Company",
  "description": "Company description",
  "domain": "mycompany.com",
  "settings": {
    "allow_public_repos": false,
    "default_repo_visibility": "private"
  },
  "max_users": 100,
  "max_repos": 50,
  "max_teams": 20
}
```

**Response:**
```json
{
  "id": "org_uuid",
  "name": "my-company",
  "display_name": "My Company",
  "description": "Company description",
  "domain": "mycompany.com",
  "created_by": "user_uuid",
  "owner_id": "user_uuid",
  "settings": {...},
  "is_active": true,
  "max_users": 100,
  "max_repos": 50,
  "max_teams": 20,
  "user_count": 1,
  "team_count": 0,
  "created_at": "2024-01-15T10:30:00Z",
  "updated_at": "2024-01-15T10:30:00Z"
}
```

### List Organizations

Get organizations accessible to the user.

```http
GET /organizations
Authorization: Bearer token
```

**Query Parameters:**
- `skip` (integer): Number of organizations to skip
- `limit` (integer): Maximum number of organizations to return

### Add User to Organization

Add a user to an organization.

```http
POST /organizations/{org_id}/users/{user_id}
Authorization: Bearer token
```

**Response:**
```json
{
  "message": "User added to organization successfully"
}
```

### Remove User from Organization

Remove a user from an organization.

```http
DELETE /organizations/{org_id}/users/{user_id}
Authorization: Bearer token
```

## Team Management

### Create Team

Create a new team within an organization.

```http
POST /organizations/{org_id}/teams
Authorization: Bearer token
```

**Request Body:**
```json
{
  "name": "backend-team",
  "display_name": "Backend Development Team",
  "description": "Handles backend API development",
  "lead_id": "user_uuid",
  "settings": {
    "repo_permissions": ["read", "write"]
  }
}
```

### Add User to Team

Add a user to a team.

```http
POST /teams/{team_id}/users/{user_id}
Authorization: Bearer token
```

### Remove User from Team

Remove a user from a team.

```http
DELETE /teams/{team_id}/users/{user_id}
Authorization: Bearer token
```

### Get Team Users

Get all users in a team.

```http
GET /teams/{team_id}/users
Authorization: Bearer token
```

## Compliance & Data Management

### Request Data Deletion (GDPR)

Submit a data deletion request.

```http
POST /compliance/data-deletion
Authorization: Bearer token
```

**Request Body:**
```json
{
  "request_type": "deletion",
  "legal_basis": "gdpr",
  "justification": "User requested account deletion",
  "priority": "normal",
  "data_types": ["user_data", "audit_logs"],
  "exclude_data_types": []
}
```

**Response:**
```json
{
  "request_id": "deletion_request_uuid",
  "user_id": "user_uuid",
  "request_type": "deletion",
  "status": "pending",
  "created_at": "2024-01-15T10:30:00Z"
}
```

### Request Data Export (GDPR)

Submit a data export request.

```http
POST /compliance/data-export
Authorization: Bearer token
```

**Request Body:**
```json
{
  "format": "json",
  "data_types": ["user_profile", "audit_logs"],
  "date_range_start": "2023-01-01T00:00:00Z",
  "date_range_end": "2024-01-15T23:59:59Z",
  "priority": "normal"
}
```

### Get Data Export

Download exported data.

```http
GET /compliance/exports/{request_id}/download
Authorization: Bearer token
```

Returns a file download with the exported data.

### Manage Retention Policies

Create or update data retention policies.

```http
POST /compliance/retention-policies
Authorization: Bearer token
```

**Request Body:**
```json
{
  "name": "audit-logs-retention",
  "display_name": "Audit Logs Retention",
  "description": "Retain audit logs for 7 years",
  "data_type": "audit_logs",
  "retention_years": 7,
  "deletion_method": "hard_delete",
  "auto_delete": true,
  "organization_id": null,
  "legal_hold": false,
  "compliance_frameworks": ["gdpr", "sox"]
}
```

## Audit & Monitoring

### Query Audit Logs

Search and filter audit logs.

```http
GET /audit/logs
Authorization: Bearer token
```

**Query Parameters:**
- `user_id` (string): Filter by user
- `operation` (string): Filter by operation type
- `resource_type` (string): Filter by resource type
- `resource_id` (string): Filter by specific resource
- `severity` (string): Filter by severity level
- `start_date` (string): Start date for filtering
- `end_date` (string): End date for filtering
- `skip` (integer): Number of logs to skip
- `limit` (integer): Maximum number of logs to return

**Response:**
```json
{
  "logs": [
    {
      "log_id": "audit_log_uuid",
      "timestamp": "2024-01-15T10:30:00Z",
      "user_id": "user_uuid",
      "operation": "repo.connect",
      "action": "create",
      "resource_type": "repository",
      "resource_id": "owner/repo-name",
      "severity": "info",
      "client_ip": "192.168.1.100",
      "metadata": {
        "repo_provider": "github",
        "repo_owner": "owner"
      }
    }
  ],
  "total": 1,
  "skip": 0,
  "limit": 50
}
```

### Get Audit Summary

Get audit statistics and summary.

```http
GET /audit/summary
Authorization: Bearer token
```

**Query Parameters:**
- `start_date` (string): Start date for analysis
- `end_date` (string): End date for analysis

**Response:**
```json
{
  "total_logs": 15420,
  "error_logs": 23,
  "operations": {
    "auth.login": 1250,
    "repo.connect": 45,
    "query.search": 8900
  },
  "severities": {
    "info": 15200,
    "warning": 180,
    "error": 40
  },
  "active_users": 1250,
  "period": {
    "start": "2024-01-01T00:00:00Z",
    "end": "2024-01-15T23:59:59Z"
  }
}
```

## System Administration

### System Health Check

Get overall system health status.

```http
GET /health
```

**Response:**
```json
{
  "status": "healthy",
  "timestamp": "2024-01-15T10:30:00Z",
  "services": {
    "database": "healthy",
    "redis": "healthy",
    "qdrant": "healthy",
    "ollama": "healthy"
  },
  "version": "1.0.0"
}
```

### System Metrics

Get detailed system metrics.

```http
GET /metrics
```

Returns Prometheus-compatible metrics for monitoring.

### System Configuration

Get system configuration (admin only).

```http
GET /admin/config
Authorization: Bearer admin_token
```

## Error Handling

All API endpoints use standard HTTP status codes:

- `200 OK`: Successful request
- `201 Created`: Resource created successfully
- `400 Bad Request`: Invalid request data
- `401 Unauthorized`: Authentication required
- `403 Forbidden`: Insufficient permissions
- `404 Not Found`: Resource not found
- `422 Unprocessable Entity`: Validation error
- `429 Too Many Requests`: Rate limit exceeded
- `500 Internal Server Error`: Server error
- `503 Service Unavailable`: Service temporarily unavailable

### Error Response Format

```json
{
  "error": {
    "code": "VALIDATION_ERROR",
    "message": "Invalid request data",
    "details": {
      "field": "email",
      "reason": "Invalid email format"
    }
  },
  "timestamp": "2024-01-15T10:30:00Z",
  "request_id": "request_uuid"
}
```

## Rate Limiting

API endpoints are rate limited to prevent abuse:

- **Authenticated requests**: 1000 requests per hour
- **Anonymous requests**: 100 requests per hour
- **Query endpoints**: 50 requests per minute

Rate limit headers are included in responses:

```
X-RateLimit-Limit: 1000
X-RateLimit-Remaining: 999
X-RateLimit-Reset: 1640995200
```

## Webhooks

The platform supports webhooks for real-time updates.

### Repository Webhooks

GitHub/GitLab webhooks for automatic repository updates:

```http
POST /webhooks/github/{repo_id}
X-Hub-Signature-256: sha256_signature
```

**Supported Events:**
- `push`: Code changes
- `pull_request`: PR updates
- `delete`: Branch/tag deletion

### Organization Webhooks

```http
POST /webhooks/organization/{org_id}
```

## SDKs and Libraries

### Python SDK

```python
from talktogitlab import Client

client = Client(api_key="your_api_key")

# Query code
result = client.query("How does authentication work?", repo_id="owner/repo")

# Manage repositories
client.repos.connect("github", "owner", "repo-name")
```

### JavaScript SDK

```javascript
import { TalkToGitLab } from 'talktogitlab-sdk';

const client = new TalkToGitLab({ apiKey: 'your_api_key' });

// Query code
const result = await client.query({
  question: 'How does authentication work?',
  repoId: 'owner/repo'
});
```

## Changelog

### Version 1.0.0
- Initial release with core AI code intelligence features
- Multi-repository support
- Organization and team management
- GDPR/CCPA compliance features
- Comprehensive audit logging

## Support

For API support and questions:

- **Documentation**: https://docs.talktogitlab.com
- **API Explorer**: https://api.talktogitlab.com/docs
- **Support**: support@talktogitlab.com
- **Community**: https://community.talktogitlab.com

---

*This documentation is automatically generated from the OpenAPI specification. Last updated: 2024-01-15*
