# CI/CD Pipeline Documentation

Comprehensive guide for setting up and using the CI/CD pipelines for TalkToGitLab.

## Table of Contents

- [Overview](#overview)
- [GitHub Actions Setup](#github-actions-setup)
- [GitLab CI Setup](#gitlab-ci-setup)
- [Pipeline Stages](#pipeline-stages)
- [Environment Configuration](#environment-configuration)
- [Deployment Strategies](#deployment-strategies)
- [Monitoring and Rollback](#monitoring-and-rollback)
- [Security Considerations](#security-considerations)
- [Troubleshooting](#troubleshooting)

## Overview

The TalkToGitLab CI/CD pipeline provides automated testing, building, and deployment capabilities using both GitHub Actions and GitLab CI/CD. The pipeline ensures code quality, security, and reliable deployments across multiple environments.

### Pipeline Features

- **Multi-platform builds**: Linux (amd64/arm64)
- **Comprehensive testing**: Unit, integration, and end-to-end tests
- **Security scanning**: Vulnerability and compliance checks
- **Automated deployments**: Staging and production with rollback capabilities
- **Performance testing**: Load testing and performance validation
- **Monitoring integration**: Health checks and alerting

## GitHub Actions Setup

### Prerequisites

1. **GitHub Repository**: Ensure the repository has Actions enabled
2. **Container Registry**: GitHub Container Registry (GHCR) access
3. **Secrets Configuration**:
   - `AWS_ACCESS_KEY_ID`: AWS access key for deployments
   - `AWS_SECRET_ACCESS_KEY`: AWS secret key for deployments
   - `AWS_REGION`: AWS region for deployments
   - `SLACK_WEBHOOK_URL`: Slack webhook for notifications

### Required Secrets

```bash
# In GitHub repository settings > Secrets and variables > Actions

# AWS Credentials (for deployments)
AWS_ACCESS_KEY_ID=your-aws-access-key
AWS_SECRET_ACCESS_KEY=your-aws-secret-key
AWS_REGION=us-east-1

# Slack Notifications
SLACK_WEBHOOK_URL=https://hooks.slack.com/services/...

# SSH Keys (for server deployments)
SSH_PRIVATE_KEY=-----BEGIN OPENSSH PRIVATE KEY-----
...
-----END OPENSSH PRIVATE KEY-----

# Production Environment Variables
POSTGRES_PASSWORD=your-production-db-password
GRAFANA_PASSWORD=your-grafana-admin-password
```

### Environment Setup

1. **Staging Environment**:
   - Create a `staging` environment in GitHub
   - Configure deployment targets and secrets

2. **Production Environment**:
   - Create a `production` environment in GitHub
   - Enable required reviewers for production deployments

### Workflows

#### CI Workflow (`.github/workflows/ci.yml`)

**Triggers**: Push to main/develop, Pull requests

**Jobs**:
1. **Quality**: Code linting, formatting, security checks
2. **Test Backend**: Unit tests with coverage
3. **Test Frontend**: Component and integration tests
4. **Integration Test**: Full system integration tests
5. **Build**: Multi-platform Docker image builds
6. **Security**: Vulnerability scanning and compliance checks

#### CD Workflow (`.github/workflows/cd.yml`)

**Triggers**: Push to main, CI workflow completion

**Jobs**:
1. **Deploy Staging**: Automated staging deployment
2. **Deploy Production**: Manual production deployment with approval
3. **Performance Test**: Load testing post-deployment
4. **Compliance Check**: Security and compliance validation
5. **Update Docs**: API documentation updates

## GitLab CI Setup

### Prerequisites

1. **GitLab Repository**: Ensure CI/CD is enabled
2. **GitLab Runner**: Docker-in-Docker capable runners
3. **Container Registry**: GitLab Container Registry access

### Required Variables

```bash
# In GitLab project > Settings > CI/CD > Variables

# Container Registry
CI_REGISTRY_USER=your-gitlab-username
CI_REGISTRY_PASSWORD=your-gitlab-token

# Deployment Targets
STAGING_HOST=staging.yourdomain.com
STAGING_USER=deploy
PRODUCTION_HOST=prod.yourdomain.com
PRODUCTION_USER=deploy

# SSH Keys
SSH_PRIVATE_KEY=-----BEGIN OPENSSH PRIVATE KEY-----
...
-----END OPENSSH PRIVATE KEY-----

# Slack Notifications
SLACK_WEBHOOK_URL=https://hooks.slack.com/services/...

# Environment Variables
POSTGRES_PASSWORD=your-production-db-password
GRAFANA_PASSWORD=your-grafana-admin-password
```

### Pipeline Configuration

#### Main Pipeline (`.gitlab-ci.yml`)

**Stages**:
- `quality`: Code quality checks
- `test`: Unit and integration testing
- `build`: Docker image builds
- `deploy`: Environment deployments
- `monitor`: Post-deployment monitoring

#### Templates

**CI Templates** (`.gitlab/ci-templates.yml`):
- Test execution templates
- Docker build configurations
- Health check procedures
- Notification templates

**Deploy Templates** (`.gitlab/deploy-templates.yml`):
- Staging deployment automation
- Production blue-green deployments
- Rollback procedures
- Monitoring and performance checks

## Pipeline Stages

### 1. Quality Assurance

#### Code Quality Checks
```yaml
- Linting: flake8, eslint, black, isort
- Type checking: mypy
- Security scanning: safety, npm audit
- License compliance: fossa
```

#### Quality Gates
- **Block on critical issues**: Syntax errors, security vulnerabilities
- **Warn on quality issues**: Code style, documentation
- **Require reviews**: For code quality bypasses

### 2. Testing

#### Unit Tests
```bash
# Backend (Python)
pytest --cov=app --cov-report=xml --cov-report=term-missing

# Frontend (JavaScript/TypeScript)
npm test -- --coverage --watchAll=false
```

#### Integration Tests
```bash
# Full system tests with Docker Compose
docker-compose -f docker-compose.yml up -d
docker-compose exec -T backend pytest tests/integration/
```

#### Test Coverage Requirements
- **Backend**: 80%+ coverage
- **Frontend**: 75%+ coverage
- **Integration**: 90%+ critical path coverage

### 3. Building

#### Docker Image Strategy
```dockerfile
# Multi-stage builds for optimization
FROM python:3.11-slim as builder
# Build dependencies

FROM python:3.11-slim
# Runtime image with security hardening
```

#### Image Tagging Strategy
```
latest          # Latest build
main            # Latest main branch
v1.2.3          # Release tags
feature-xyz     # Feature branches
pr-123          # Pull requests
```

#### Build Caching
- Layer caching with BuildKit
- Dependency caching between builds
- Registry-based cache mounts

### 4. Security Scanning

#### Container Scanning
```bash
# Trivy vulnerability scanning
trivy image --security-checks vuln,secret,misconfig myimage:latest

# SBOM generation
trivy image --format spdx-json myimage:latest
```

#### Code Security
```bash
# Secret detection
trivy fs --security-checks secret .

# Dependency vulnerability checks
safety check
npm audit --audit-level moderate
```

### 5. Deployment

#### Staging Deployment
- **Trigger**: Automatic on main branch push
- **Strategy**: Rolling update
- **Verification**: Health checks + smoke tests
- **Duration**: 5-10 minutes

#### Production Deployment
- **Trigger**: Manual approval required
- **Strategy**: Blue-green deployment
- **Verification**: Extended health checks + performance tests
- **Rollback**: Automatic rollback on failure
- **Duration**: 15-30 minutes

## Environment Configuration

### Environment Variables

#### Application Configuration
```bash
# Application
APP_NAME=TalkToGitLab
ENVIRONMENT=production
DEBUG=false

# Database
DATABASE_URL=postgresql://user:password@postgres/db

# External Services
REDIS_URL=redis://redis:6379
QDRANT_URL=http://qdrant:6333
OLLAMA_BASE_URL=http://ollama:11434
```

#### Deployment Configuration
```bash
# Docker Compose overrides
COMPOSE_FILE=docker-compose.yml:docker-compose.prod.yml

# Resource limits
BACKEND_CPU_LIMIT=1.0
BACKEND_MEMORY_LIMIT=1G
FRONTEND_CPU_LIMIT=0.5
FRONTEND_MEMORY_LIMIT=256M
```

### Environment-Specific Settings

#### Staging Environment
```yaml
environment:
  name: staging
  url: https://staging-app.talktogitlab.com

variables:
  DOMAIN: staging-app.talktogitlab.com
  ENVIRONMENT: staging
  LOG_LEVEL: INFO
```

#### Production Environment
```yaml
environment:
  name: production
  url: https://app.talktogitlab.com

variables:
  DOMAIN: app.talktogitlab.com
  ENVIRONMENT: production
  LOG_LEVEL: WARNING
```

## Deployment Strategies

### Blue-Green Deployment

```bash
# 1. Scale up new version
docker-compose up -d --scale backend=2 frontend=2

# 2. Health checks
curl -f http://localhost:8000/health
curl -f http://localhost:80/health

# 3. Switch traffic (update load balancer)
# Update nginx/traefik configuration

# 4. Scale down old version
docker-compose up -d --scale backend=1 frontend=1
```

### Canary Deployment

```bash
# Deploy new version to 10% of traffic
kubectl set image deployment/backend backend=new-version
kubectl scale deployment backend-canary --replicas=1

# Monitor metrics
# If successful, scale to 100%
kubectl scale deployment backend --replicas=0
kubectl scale deployment backend-canary --replicas=3
```

### Rolling Update

```bash
# Zero-downtime rolling update
docker-compose up -d --no-deps backend

# Health check each instance
for i in {1..3}; do
  if curl -f http://backend-$i:8000/health; then
    echo "Instance $i healthy"
  else
    echo "Instance $i failed"
    exit 1
  fi
done
```

## Monitoring and Rollback

### Health Checks

#### Application Health
```bash
# Backend health
curl -f http://localhost:8000/health

# Frontend health
curl -f http://localhost:80/health

# Database health
pg_isready -h postgres -U user -d db
```

#### Infrastructure Health
```bash
# Docker containers
docker ps --filter "health=healthy"

# System resources
docker stats --no-stream

# Network connectivity
curl -f http://monitoring.talktogitlab.com/-/healthy
```

### Rollback Procedures

#### Automatic Rollback
```yaml
- name: Rollback on failure
  if: failure()
  run: |
    make rollback
    make health-check
```

#### Manual Rollback
```bash
# Quick rollback
make rollback

# Full rollback with backup restore
make db-restore file=backup.sql
make prod-up
```

### Monitoring Integration

#### Prometheus Metrics
```yaml
# Deployment metrics
deployment_success_total{environment="production"} 1
deployment_duration_seconds{environment="production"} 420
rollback_total{environment="production"} 0
```

#### Alerting Rules
```yaml
# Deployment failure alerts
- alert: DeploymentFailed
  expr: deployment_success == 0
  for: 5m
  labels:
    severity: critical

# Performance degradation
- alert: PostDeploymentLatencyIncrease
  expr: rate(http_request_duration_seconds[5m]) > 1.2
  for: 10m
  labels:
    severity: warning
```

## Security Considerations

### Secret Management

#### GitHub Secrets
- Encrypted at rest
- Only accessible to repository collaborators
- Rotated regularly (90 days)

#### GitLab Variables
- Masked in logs
- Protected branches only
- Environment-scoped access

### Access Control

#### Pipeline Permissions
```yaml
permissions:
  contents: read
  deployments: write
  security-events: write
  packages: write
```

#### Deployment Keys
- SSH keys with minimal permissions
- Separate keys per environment
- Regular rotation (30 days)

### Compliance

#### Security Scanning
- **SAST**: Static Application Security Testing
- **DAST**: Dynamic Application Security Testing
- **Container Scanning**: Image vulnerability scans
- **Dependency Scanning**: Third-party library checks

#### Audit Trail
- Pipeline execution logs
- Deployment history
- Access logs
- Change tracking

## Troubleshooting

### Common Issues

#### Build Failures
```bash
# Check build logs
docker build --progress=plain .

# Debug in container
docker run -it --entrypoint /bin/bash myimage:latest

# Check disk space
df -h
```

#### Test Failures
```bash
# Run tests locally
make test

# Debug test environment
docker-compose -f docker-compose.yml up -d
docker-compose exec backend bash

# Check service dependencies
docker-compose ps
```

#### Deployment Failures
```bash
# Check deployment logs
make logs-tail

# Verify environment
make health-check

# Check resource usage
docker stats

# Manual deployment verification
curl -I https://app.talktogitlab.com
```

### Debugging Tools

#### Pipeline Debugging
```bash
# GitHub Actions
- Use `debug` logging level
- Add `set -x` to scripts
- Use `actions/upload-artifact` for logs

# GitLab CI
- Use `artifacts:reports:junit` for test results
- Enable debug logging with `CI_DEBUG_TRACE=true`
- Use `before_script` for debugging setup
```

#### Remote Debugging
```bash
# SSH into deployment server
ssh deploy@production-server

# Check service status
docker-compose ps
docker-compose logs backend

# Test service connectivity
curl http://localhost:8000/health
curl http://localhost:80/health
```

### Performance Issues

#### Slow Builds
- Enable BuildKit: `DOCKER_BUILDKIT=1`
- Use multi-stage builds
- Optimize layer caching
- Use registry cache mounts

#### Slow Tests
- Parallel test execution
- Test result caching
- Selective test running
- Resource optimization

#### Slow Deployments
- Pre-pull images
- Optimize health checks
- Parallel service startup
- Network optimization

### Support and Escalation

#### Response Times
- **P0 (Critical)**: 15 minutes
- **P1 (High)**: 1 hour
- **P2 (Medium)**: 4 hours
- **P3 (Low)**: 24 hours

#### Escalation Path
1. **Developer**: Initial investigation
2. **Tech Lead**: Code review and architecture
3. **DevOps Team**: Infrastructure and deployment
4. **Management**: Business impact assessment

---

*This CI/CD documentation should be reviewed quarterly and updated with new best practices and security requirements.*
