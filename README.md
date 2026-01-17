# TalkToGitLab - AI Code Intelligence Platform

An enterprise-grade AI-powered code intelligence platform that provides natural language querying capabilities for code repositories. Built with FastAPI, React, and integrated with vector databases for semantic search.

## 🚀 Features

### Core Capabilities
- **Natural Language Code Queries**: Ask questions about your codebase in plain English
- **Multi-Repository Support**: Index and query across multiple GitHub/GitLab repositories
- **Semantic Code Search**: Vector-based search with embeddings for accurate results
- **Real-time Indexing**: Webhook-based incremental updates as code changes
- **Multi-Language Support**: Tree-sitter powered parsing for 20+ programming languages

### Enterprise Features
- **Organization & Team Management**: Multi-tenant architecture with RBAC
- **Compliance & Security**: GDPR/CCPA compliance with data retention policies
- **Audit Logging**: Comprehensive audit trails for all operations
- **Enterprise Authentication**: LDAP/SAML integration
- **Access Control**: Repository-level permissions and team-based access

### AI & ML Integration
- **Multiple LLM Providers**: Ollama, OpenAI, Anthropic support
- **RAG Pipeline**: Retrieval-augmented generation for accurate answers
- **Model Selection**: Automatic model selection based on security requirements
- **Embedding Optimization**: Qdrant vector database with hybrid search

### Observability & Operations
- **Production Monitoring**: Prometheus + Grafana dashboards
- **Distributed Tracing**: Jaeger integration for request tracing
- **Health Checks**: Automated service health monitoring
- **Backup & Recovery**: Automated database backups and disaster recovery

## 🏗️ Architecture

```
┌─────────────────┐    ┌─────────────────┐    ┌─────────────────┐
│   Web Frontend  │    │   FastAPI       │    │   PostgreSQL    │
│   (React)       │◄──►│   Backend       │◄──►│   + pgvector    │
│                 │    │                 │    │                 │
└─────────────────┘    └─────────────────┘    └─────────────────┘
         │                       │                       │
         ▼                       ▼                       ▼
┌─────────────────┐    ┌─────────────────┐    ┌─────────────────┐
│   Nginx         │    │   Redis Cache   │    │   Qdrant        │
│   (Load Balancer│◄──►│                 │◄──►│   Vector DB     │
│    & Proxy)     │    │                 │    │                 │
└─────────────────┘    └─────────────────┘    └─────────────────┘
         │                       │                       │
         ▼                       ▼                       ▼
┌─────────────────┐    ┌─────────────────┐    ┌─────────────────┐
│   Prometheus    │    │   Ollama        │    │   Traefik       │
│   Monitoring    │◄──►│   AI Models     │◄──►│   (Load Balancer│
│                 │    │                 │    │    & SSL)       │
└─────────────────┘    └─────────────────┘    └─────────────────┘
```

## 📋 Prerequisites

- Docker & Docker Compose
- Git
- Python 3.11+
- Node.js 18+
- PostgreSQL (for local development)

## 🚀 Quick Start

### Development Setup

1. **Clone the repository**
   ```bash
   git clone https://github.com/your-org/talktogitlab.git
   cd talktogitlab
   ```

2. **Start development environment**
   ```bash
   make dev-up
   ```

3. **Access the application**
   - Frontend: http://localhost:3000
   - Backend API: http://localhost:8000
   - API Documentation: http://localhost:8000/docs

### Production Deployment

1. **Configure environment**
   ```bash
   cp .env.prod.example .env.prod
   # Edit .env.prod with your values
   ```

2. **Deploy to production**
   ```bash
   make deploy
   ```

3. **Check health**
   ```bash
   make health-check
   ```

## 🔧 Configuration

### Environment Variables

| Variable | Description | Default |
|----------|-------------|---------|
| `DATABASE_URL` | PostgreSQL connection string | Required |
| `REDIS_URL` | Redis connection URL | `redis://redis:6379` |
| `QDRANT_URL` | Qdrant vector database URL | `http://qdrant:6333` |
| `OLLAMA_BASE_URL` | Ollama API endpoint | `http://ollama:11434` |
| `SECRET_KEY` | JWT signing key | Required in production |
| `GITHUB_CLIENT_ID` | GitHub OAuth client ID | Required for GitHub auth |
| `GITLAB_CLIENT_ID` | GitLab OAuth client ID | Required for GitLab auth |

### Compliance Settings

The platform supports multiple compliance frameworks:

- **GDPR**: Right to be forgotten, data portability
- **CCPA**: California Consumer Privacy Act compliance
- **HIPAA**: Healthcare data protection
- **SOX**: Financial reporting compliance

Configure compliance settings in the admin panel or via API.

## 📚 API Documentation

### Authentication
```bash
# Login with GitHub
POST /api/v1/auth/github/login

# Login with GitLab
POST /api/v1/auth/gitlab/login

# Enterprise auth (LDAP/SAML)
POST /api/v1/auth/enterprise/login
```

### Repository Management
```bash
# Connect a repository
POST /api/v1/repos/connect

# List repositories
GET /api/v1/repos

# Get repository details
GET /api/v1/repos/{repo_id}
```

### Code Queries
```bash
# Ask a question about code
POST /api/v1/query
{
  "question": "How does the authentication system work?",
  "repo_id": "owner/repo-name",
  "context": "optional additional context"
}
```

### Organization Management
```bash
# Create organization
POST /api/v1/organizations

# Manage teams
POST /api/v1/organizations/{org_id}/teams

# Add team members
POST /api/v1/teams/{team_id}/users/{user_id}
```

### Compliance & Data Management
```bash
# Request data deletion (GDPR)
POST /api/v1/compliance/data-deletion

# Request data export (GDPR)
POST /api/v1/compliance/data-export

# Manage retention policies
POST /api/v1/compliance/retention-policies
```

## 🔍 Monitoring & Observability

### Dashboards
- **Grafana**: http://localhost:3001 (admin/admin)
- **Prometheus**: http://localhost:9090
- **Jaeger**: http://localhost:16686

### Key Metrics
- API response times and error rates
- Database query performance
- Vector search latency
- AI model inference times
- Resource utilization (CPU, memory, disk)

### Alerting
Automatic alerts for:
- Service downtime
- High error rates
- Resource exhaustion
- Security incidents
- Performance degradation

## 🔒 Security

### Authentication Methods
- **OAuth 2.0**: GitHub, GitLab integration
- **Enterprise SSO**: LDAP, SAML 2.0
- **JWT Tokens**: Stateless authentication
- **API Keys**: For service-to-service communication

### Authorization
- **Role-Based Access Control (RBAC)**: Hierarchical permissions
- **Organization Isolation**: Multi-tenant data separation
- **Repository-Level Access**: Granular repository permissions
- **Audit Logging**: All actions tracked and logged

### Data Protection
- **Encryption at Rest**: Database and file encryption
- **TLS Everywhere**: End-to-end encryption
- **Data Retention Policies**: Automated data cleanup
- **Backup Encryption**: Encrypted database backups

## 🚀 Scaling & Performance

### Horizontal Scaling
```bash
# Scale backend services
make prod-scale service=backend replicas=3

# Scale frontend services
make prod-scale service=frontend replicas=2
```

### Performance Optimization
- **Database Indexing**: Optimized queries with proper indexing
- **Caching Strategy**: Redis for session and query caching
- **Vector Search Optimization**: Qdrant with HNSW indexing
- **Load Balancing**: Traefik with automatic service discovery

### Resource Requirements

| Component | CPU | Memory | Storage |
|-----------|-----|--------|---------|
| Backend | 1-2 cores | 1-2 GB | 10 GB |
| Frontend | 0.5 cores | 256 MB | 5 GB |
| PostgreSQL | 1-2 cores | 2-4 GB | 50+ GB |
| Qdrant | 1-2 cores | 2-8 GB | 100+ GB |
| Redis | 0.5 cores | 512 MB | 10 GB |
| Ollama | 2-4 cores | 8-16 GB | 20+ GB |

## 🧪 Testing

### Running Tests
```bash
# Unit tests
pytest backend/tests/ -v

# Integration tests
make test-integration

# End-to-end tests
make test-e2e
```

### Test Coverage
- **Unit Tests**: 85%+ code coverage
- **Integration Tests**: API endpoint testing
- **E2E Tests**: Full user workflow testing
- **Performance Tests**: Load testing and benchmarking

## 🤝 Contributing

1. Fork the repository
2. Create a feature branch (`git checkout -b feature/amazing-feature`)
3. Commit your changes (`git commit -m 'Add amazing feature'`)
4. Push to the branch (`git push origin feature/amazing-feature`)
5. Open a Pull Request

### Development Guidelines
- Follow PEP 8 for Python code
- Use TypeScript for frontend development
- Write comprehensive tests for new features
- Update documentation for API changes
- Ensure security best practices

## 📄 License

This project is licensed under the MIT License - see the [LICENSE](LICENSE) file for details.

## 🙏 Acknowledgments

- **FastAPI**: Modern Python web framework
- **React**: Frontend JavaScript library
- **PostgreSQL**: Advanced open source database
- **Qdrant**: Vector similarity search engine
- **Ollama**: Local AI model serving
- **Prometheus**: Monitoring and alerting toolkit

## 📞 Support

- **Documentation**: [docs/](docs/)
- **Issues**: [GitHub Issues](https://github.com/your-org/talktogitlab/issues)
- **Discussions**: [GitHub Discussions](https://github.com/your-org/talktogitlab/discussions)

---

Built with ❤️ for developers, by developers.
