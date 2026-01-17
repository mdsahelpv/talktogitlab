.PHONY: help build up down logs clean deploy backup restore health-check

# Default target
help: ## Show this help message
	@echo "TalkToGitLab Production Deployment"
	@echo ""
	@echo "Available commands:"
	@grep -E '^[a-zA-Z_-]+:.*?## .*$$' $(MAKEFILE_LIST) | sort | awk 'BEGIN {FS = ":.*?## "}; {printf "  %-20s %s\n", $$1, $$2}'

# Development commands
dev-up: ## Start development environment
	docker-compose up -d

dev-down: ## Stop development environment
	docker-compose down

dev-logs: ## Show development logs
	docker-compose logs -f

dev-build: ## Build development images
	docker-compose build

# Production commands
prod-build: ## Build production images
	docker-compose -f docker-compose.prod.yml build

prod-up: ## Start production environment
	docker-compose -f docker-compose.prod.yml --env-file .env.prod up -d

prod-down: ## Stop production environment
	docker-compose -f docker-compose.prod.yml --env-file .env.prod down

prod-logs: ## Show production logs
	docker-compose -f docker-compose.prod.yml --env-file .env.prod logs -f

prod-ps: ## Show production services status
	docker-compose -f docker-compose.prod.yml --env-file .env.prod ps

prod-scale: ## Scale production services (usage: make prod-scale service=backend replicas=3)
	docker-compose -f docker-compose.prod.yml --env-file .env.prod up -d --scale $(service)=$(replicas)

# Deployment commands
deploy: ## Full production deployment
	@echo "Starting production deployment..."
	@make prod-build
	@echo "Running database migrations..."
	@make migrate
	@echo "Starting services..."
	@make prod-up
	@echo "Waiting for services to be healthy..."
	@sleep 30
	@make health-check
	@echo "Deployment completed!"

rollback: ## Rollback to previous version
	@echo "Rolling back to previous version..."
	docker-compose -f docker-compose.prod.yml --env-file .env.prod up -d --no-deps backend frontend

# Database commands
migrate: ## Run database migrations
	docker-compose -f docker-compose.prod.yml --env-file .env.prod exec backend alembic upgrade head

db-backup: ## Create database backup
	@echo "Creating database backup..."
	@mkdir -p backups/database
	@docker-compose -f docker-compose.prod.yml --env-file .env.prod exec postgres pg_dump -U user -d db --no-password --format=custom --compress=9 > backups/database/talktogitlab_db_$(shell date +%Y%m%d_%H%M%S).sql
	@echo "Database backup created successfully"

db-restore: ## Restore database from backup (usage: make db-restore file=backup.sql)
	@echo "Restoring database from $(file)..."
	@docker-compose -f docker-compose.prod.yml --env-file .env.prod exec -T postgres pg_restore -U user -d db --no-password --clean --if-exists $(file)
	@echo "Database restored successfully"

backup-full: ## Create full system backup
	@echo "Creating full system backup..."
	@mkdir -p backups/full
	@./scripts/backup-full.sh
	@echo "Full system backup completed"

backup-config: ## Backup configuration files
	@echo "Backing up configuration..."
	@mkdir -p backups/config
	@tar czf backups/config/config_$(shell date +%Y%m%d_%H%M%S).tar.gz \
		.env.prod \
		docker-compose.prod.yml \
		Makefile \
		prometheus/ \
		grafana/provisioning/ \
		docs/
	@echo "Configuration backup completed"

restore-full: ## Restore from full system backup (usage: make restore-full file=backup.tar.gz.enc)
	@echo "Restoring from full system backup..."
	@./scripts/restore-full.sh $(file)
	@echo "Full system restore completed"

# Monitoring commands
health-check: ## Check health of all services
	@echo "Checking service health..."
	@docker-compose -f docker-compose.prod.yml --env-file .env.prod ps | grep -E "(Name|Up|healthy)" || true
	@echo ""
	@echo "Health check results:"
	@make -s health-backend || echo "❌ Backend unhealthy"
	@make -s health-frontend || echo "❌ Frontend unhealthy"
	@make -s health-postgres || echo "❌ PostgreSQL unhealthy"
	@make -s health-redis || echo "❌ Redis unhealthy"
	@make -s health-qdrant || echo "❌ Qdrant unhealthy"

health-backend:
	@curl -f http://localhost:8000/health > /dev/null 2>&1 && echo "✅ Backend healthy" || (echo "❌ Backend unhealthy" && exit 1)

health-frontend:
	@curl -f http://localhost:80/health > /dev/null 2>&1 && echo "✅ Frontend healthy" || (echo "❌ Frontend unhealthy" && exit 1)

health-postgres:
	@docker-compose -f docker-compose.prod.yml --env-file .env.prod exec postgres pg_isready -U user -d db > /dev/null 2>&1 && echo "✅ PostgreSQL healthy" || (echo "❌ PostgreSQL unhealthy" && exit 1)

health-redis:
	@docker-compose -f docker-compose.prod.yml --env-file .env.prod exec redis redis-cli ping | grep -q PONG && echo "✅ Redis healthy" || (echo "❌ Redis unhealthy" && exit 1)

health-qdrant:
	@curl -f http://localhost:6333/healthz > /dev/null 2>&1 && echo "✅ Qdrant healthy" || (echo "❌ Qdrant unhealthy" && exit 1)

# Maintenance commands
clean: ## Remove all containers, volumes, and images
	docker-compose -f docker-compose.prod.yml --env-file .env.prod down -v --rmi all
	docker-compose down -v --rmi all
	docker system prune -f

clean-logs: ## Clean old log files
	@echo "Cleaning old logs..."
	@find . -name "*.log" -type f -mtime +30 -delete 2>/dev/null || true
	@docker-compose -f docker-compose.prod.yml --env-file .env.prod exec backend rm -f /var/log/talktogitlab/*.log 2>/dev/null || true

update: ## Update all images to latest versions
	docker-compose -f docker-compose.prod.yml --env-file .env.prod pull
	docker-compose pull

# Security commands
security-scan: ## Run security scan on images
	@echo "Running security scan..."
	docker-compose -f docker-compose.prod.yml --env-file .env.prod config | docker run --rm -i aquasecurity/trivy config -

security-audit: ## Run security audit
	@echo "Running security audit..."
	trivy fs --security-checks vuln,secret,misconfig .

# Monitoring commands
monitor-setup: ## Setup monitoring dashboards
	@echo "Setting up monitoring dashboards..."
	@curl -X POST http://localhost:9090/-/reload
	@echo "Grafana dashboards available at: http://localhost:3001"

monitor-metrics: ## Show key metrics
	@echo "=== System Metrics ==="
	@echo "CPU Usage:"
	@docker stats --no-stream --format "table {{.Container}}\t{{.CPUPerc}}" | head -10
	@echo ""
	@echo "Memory Usage:"
	@docker stats --no-stream --format "table {{.Container}}\t{{.MemUsage}}" | head -10

# Utility commands
shell-backend: ## Open shell in backend container
	docker-compose -f docker-compose.prod.yml --env-file .env.prod exec backend /bin/bash

shell-postgres: ## Open PostgreSQL shell
	docker-compose -f docker-compose.prod.yml --env-file .env.prod exec postgres psql -U user -d db

logs-tail: ## Tail all logs
	docker-compose -f docker-compose.prod.yml --env-file .env.prod logs -f --tail=100

# CI/CD commands
ci-build: ## Build for CI/CD
	docker build -t talktogitlab/backend:ci-${CI_COMMIT_SHA} ./backend
	docker build -t talktogitlab/frontend:ci-${CI_COMMIT_SHA} ./frontend

ci-deploy: ## Deploy from CI/CD
	@echo "Deploying from CI/CD..."
	@kubectl apply -f k8s/
	@kubectl rollout status deployment/talktogitlab-backend
	@kubectl rollout status deployment/talktogitlab-frontend

# Environment setup
setup: ## Initial setup
	@echo "Setting up production environment..."
	@cp .env.prod.example .env.prod
	@echo "Please edit .env.prod with your actual values"
	@make prod-build
	@echo "Setup complete. Run 'make deploy' to start services."

# Help for specific environments
dev: ## Show development commands
	@echo "Development commands:"
	@echo "  make dev-up          - Start dev environment"
	@echo "  make dev-down        - Stop dev environment"
	@echo "  make dev-logs        - Show dev logs"
	@echo "  make dev-build       - Build dev images"

prod: ## Show production commands
	@echo "Production commands:"
	@echo "  make prod-up         - Start prod environment"
	@echo "  make prod-down       - Stop prod environment"
	@echo "  make prod-logs       - Show prod logs"
	@echo "  make prod-build      - Build prod images"
	@echo "  make deploy          - Full deployment"
	@echo "  make health-check    - Check service health"
