#!/bin/bash

# Full system restore script for TalkToGitLab
# This script restores all system components from a complete backup

set -e  # Exit on any error

# Configuration
BACKUP_FILE="$1"
RESTORE_COMPOSE_FILE="docker-compose.prod.yml"
ENV_FILE=".env.prod"

# Colors for output
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
NC='\033[0m' # No Color

# Logging functions
log_info() {
    echo -e "${GREEN}[INFO]${NC} $1"
}

log_warn() {
    echo -e "${YELLOW}[WARN]${NC} $1"
}

log_error() {
    echo -e "${RED}[ERROR]${NC} $1"
}

# Validate input
if [ -z "$BACKUP_FILE" ]; then
    log_error "Usage: $0 <backup_file.tar.gz[.enc]>"
    log_error "Example: $0 /backups/full_system_20240115_143022.tar.gz.enc"
    exit 1
fi

if [ ! -f "$BACKUP_FILE" ]; then
    log_error "Backup file not found: $BACKUP_FILE"
    exit 1
fi

# Check if running as root or with sudo
if [[ $EUID -eq 0 ]]; then
    log_warn "Running as root - this may cause permission issues"
fi

log_info "Starting full system restore from: $BACKUP_FILE"

# Create temporary restore directory
RESTORE_DIR="/tmp/talktogitlab_restore_$(date +%s)"
mkdir -p "$RESTORE_DIR"

# Function to cleanup on error
cleanup() {
    log_error "Restore failed, cleaning up..."
    rm -rf "$RESTORE_DIR"
    exit 1
}

trap cleanup ERR

# 1. Decrypt backup if encrypted
DECRYPTED_FILE="$BACKUP_FILE"
if [[ "$BACKUP_FILE" == *.enc ]]; then
    log_info "Decrypting backup file..."
    DECRYPTED_FILE="${RESTORE_DIR}/backup.tar.gz"

    if [ -z "${ENCRYPTION_KEY}" ]; then
        log_error "Encryption key not provided. Set ENCRYPTION_KEY environment variable."
        exit 1
    fi

    openssl enc -d -aes-256-cbc -in "$BACKUP_FILE" -out "$DECRYPTED_FILE" -k "${ENCRYPTION_KEY}"

    if [ $? -ne 0 ]; then
        log_error "Failed to decrypt backup file"
        exit 1
    fi

    log_info "Backup decrypted successfully"
else
    log_info "Backup file is not encrypted"
fi

# 2. Extract backup
log_info "Extracting backup archive..."
tar xzf "$DECRYPTED_FILE" -C "$RESTORE_DIR"

# Find the extracted backup directory
BACKUP_ROOT=$(find "$RESTORE_DIR" -maxdepth 1 -type d -name "full_system_*" | head -1)

if [ -z "$BACKUP_ROOT" ]; then
    log_error "Could not find backup directory in extracted archive"
    exit 1
fi

log_info "Backup root directory: $BACKUP_ROOT"

# 3. Verify backup integrity
log_info "Verifying backup integrity..."

# Check for required components
REQUIRED_COMPONENTS=("database" "config")
for component in "${REQUIRED_COMPONENTS[@]}"; do
    if [ ! -d "${BACKUP_ROOT}/${component}" ]; then
        log_error "Missing required component: $component"
        exit 1
    fi
done

log_info "Backup integrity check passed"

# 4. Stop all services
log_info "Stopping all services..."
docker-compose -f "$RESTORE_COMPOSE_FILE" --env-file "$ENV_FILE" down || log_warn "Some services may not have been running"

# 5. Restore database
log_info "Restoring PostgreSQL database..."
if [ -d "${BACKUP_ROOT}/database" ]; then
    # Start PostgreSQL service
    docker-compose -f "$RESTORE_COMPOSE_FILE" --env-file "$ENV_FILE" up -d postgres

    # Wait for PostgreSQL to be ready
    log_info "Waiting for PostgreSQL to be ready..."
    for i in {1..30}; do
        if docker-compose -f "$RESTORE_COMPOSE_FILE" --env-file "$ENV_FILE" exec -T postgres pg_isready -U user -d db >/dev/null 2>&1; then
            break
        fi
        sleep 2
    done

    # Drop and recreate database to ensure clean restore
    log_info "Preparing database for restore..."
    docker-compose -f "$RESTORE_COMPOSE_FILE" --env-file "$ENV_FILE" exec -T postgres dropdb --if-exists -U user db
    docker-compose -f "$RESTORE_COMPOSE_FILE" --env-file "$ENV_FILE" exec -T postgres createdb -U user db

    # Copy backup to container and restore
    docker cp "${BACKUP_ROOT}/database" "$(docker-compose -f "$RESTORE_COMPOSE_FILE" --env-file "$ENV_FILE" ps -q postgres)":/tmp/backup_db
    docker-compose -f "$RESTORE_COMPOSE_FILE" --env-file "$ENV_FILE" exec -T postgres pg_restore -U user -d db --clean --if-exists --jobs=4 --verbose /tmp/backup_db

    log_info "Database restore completed"
else
    log_error "Database backup not found"
    exit 1
fi

# 6. Restore vector database
log_info "Restoring Qdrant vector database..."
if [ -d "${BACKUP_ROOT}/vectors" ] && [ "$(ls -A ${BACKUP_ROOT}/vectors)" ]; then
    # Start Qdrant service
    docker-compose -f "$RESTORE_COMPOSE_FILE" --env-file "$ENV_FILE" up -d qdrant

    # Wait for Qdrant to be ready
    log_info "Waiting for Qdrant to be ready..."
    for i in {1..30}; do
        if curl -f http://localhost:6333/healthz >/dev/null 2>&1; then
            break
        fi
        sleep 2
    done

    # Restore snapshots for each collection
    for snapshot_file in "${BACKUP_ROOT}"/vectors/*.tar; do
        if [ -f "$snapshot_file" ]; then
            snapshot_name=$(basename "$snapshot_file")
            collection_name=$(echo "$snapshot_name" | cut -d'_' -f1)

            log_info "Restoring collection: $collection_name from $snapshot_name"

            # Copy snapshot to container
            docker cp "$snapshot_file" "$(docker-compose -f "$RESTORE_COMPOSE_FILE" --env-file "$ENV_FILE" ps -q qdrant)":/tmp/

            # Restore snapshot
            curl -X POST "http://localhost:6333/snapshots/restore" \
                -H "Content-Type: application/json" \
                -d "{\"snapshot_name\": \"/tmp/${snapshot_name}\"}" || log_warn "Failed to restore collection $collection_name"
        fi
    done

    log_info "Vector database restore completed"
else
    log_warn "No vector database backups found, skipping"
fi

# 7. Restore Redis data
log_info "Restoring Redis data..."
if [ -f "${BACKUP_ROOT}/redis/redis_backup.rdb" ]; then
    # Start Redis service
    docker-compose -f "$RESTORE_COMPOSE_FILE" --env-file "$ENV_FILE" up -d redis

    # Copy Redis dump to container
    docker cp "${BACKUP_ROOT}/redis/redis_backup.rdb" "$(docker-compose -f "$RESTORE_COMPOSE_FILE" --env-file "$ENV_FILE" ps -q redis)":/data/dump.rdb

    # Restart Redis to load the dump
    docker-compose -f "$RESTORE_COMPOSE_FILE" --env-file "$ENV_FILE" restart redis

    log_info "Redis restore completed"
else
    log_warn "No Redis backup found, starting with empty cache"
fi

# 8. Restore configuration
log_info "Restoring configuration files..."
if [ -f "${BACKUP_ROOT}/config/config.tar.gz" ]; then
    # Create backup of current config
    mkdir -p "${RESTORE_DIR}/current_config"
    cp .env.prod "${RESTORE_DIR}/current_config/" 2>/dev/null || true
    cp docker-compose.prod.yml "${RESTORE_DIR}/current_config/" 2>/dev/null || true

    # Extract config backup
    tar xzf "${BACKUP_ROOT}/config/config.tar.gz" -C .

    log_info "Configuration restore completed"
    log_warn "Current configuration backed up to: ${RESTORE_DIR}/current_config/"
else
    log_warn "No configuration backup found"
fi

# 9. Start all services
log_info "Starting all services..."
docker-compose -f "$RESTORE_COMPOSE_FILE" --env-file "$ENV_FILE" up -d

# 10. Wait for services to be healthy
log_info "Waiting for services to be healthy..."
sleep 30

# Health checks
HEALTH_CHECK_FAILED=false

# Backend health check
if curl -f http://localhost:8000/health >/dev/null 2>&1; then
    log_info "✅ Backend is healthy"
else
    log_error "❌ Backend health check failed"
    HEALTH_CHECK_FAILED=true
fi

# Frontend health check
if curl -f http://localhost:80/health >/dev/null 2>&1; then
    log_info "✅ Frontend is healthy"
else
    log_error "❌ Frontend health check failed"
    HEALTH_CHECK_FAILED=true
fi

# Database health check
if docker-compose -f "$RESTORE_COMPOSE_FILE" --env-file "$ENV_FILE" exec -T postgres pg_isready -U user -d db >/dev/null 2>&1; then
    log_info "✅ PostgreSQL is healthy"
else
    log_error "❌ PostgreSQL health check failed"
    HEALTH_CHECK_FAILED=true
fi

# Qdrant health check
if curl -f http://localhost:6333/healthz >/dev/null 2>&1; then
    log_info "✅ Qdrant is healthy"
else
    log_error "❌ Qdrant health check failed"
    HEALTH_CHECK_FAILED=true
fi

# Redis health check
if docker-compose -f "$RESTORE_COMPOSE_FILE" --env-file "$ENV_FILE" exec -T redis redis-cli ping | grep -q PONG; then
    log_info "✅ Redis is healthy"
else
    log_error "❌ Redis health check failed"
    HEALTH_CHECK_FAILED=true
fi

# 11. Run database migrations if needed
log_info "Running database migrations..."
docker-compose -f "$RESTORE_COMPOSE_FILE" --env-file "$ENV_FILE" exec backend alembic upgrade head || log_warn "Migration may have failed - check manually"

# 12. Create restore manifest
RESTORE_MANIFEST="${BACKUP_FILE}.restore_manifest"
cat > "$RESTORE_MANIFEST" << EOF
TalkToGitLab Full System Restore Manifest
=========================================

Restore Date: $(date)
Backup File: $BACKUP_FILE
Restore Directory: $RESTORE_DIR

Components Restored:
- PostgreSQL Database: ✅
- Qdrant Vector Database: $([ -d "${BACKUP_ROOT}/vectors" ] && echo "✅" || echo "❌ (not found)")
- Redis Cache: $([ -f "${BACKUP_ROOT}/redis/redis_backup.rdb" ] && echo "✅" || echo "❌ (not found)")
- Configuration Files: $([ -f "${BACKUP_ROOT}/config/config.tar.gz" ] && echo "✅" || echo "❌ (not found)")

Health Check Results:
- Backend: $(curl -f http://localhost:8000/health >/dev/null 2>&1 && echo "✅" || echo "❌")
- Frontend: $(curl -f http://localhost:80/health >/dev/null 2>&1 && echo "✅" || echo "❌")
- PostgreSQL: $(docker-compose -f "$RESTORE_COMPOSE_FILE" --env-file "$ENV_FILE" exec -T postgres pg_isready -U user -d db >/dev/null 2>&1 && echo "✅" || echo "❌")
- Qdrant: $(curl -f http://localhost:6333/healthz >/dev/null 2>&1 && echo "✅" || echo "❌")
- Redis: $(docker-compose -f "$RESTORE_COMPOSE_FILE" --env-file "$ENV_FILE" exec -T redis redis-cli ping | grep -q PONG && echo "✅" || echo "❌")

Post-Restore Actions Required:
1. Verify application functionality
2. Check user data integrity
3. Update DNS if necessary
4. Notify users of maintenance completion
5. Review audit logs for any issues

Rollback Instructions (if needed):
1. Stop services: make prod-down
2. Restore previous config: cp ${RESTORE_DIR}/current_config/* .
3. Start services: make prod-up

EOF

log_info "Restore manifest created: $RESTORE_MANIFEST"

# 13. Cleanup
log_info "Cleaning up temporary files..."
rm -rf "$RESTORE_DIR"

if [ "$HEALTH_CHECK_FAILED" = true ]; then
    log_error "Some health checks failed. Please investigate before considering the restore complete."
    log_info "Check service logs with: make logs-tail"
    exit 1
fi

log_info "Full system restore completed successfully!"
log_info "Restore manifest: $RESTORE_MANIFEST"

# 14. Send notification (if configured)
if [ -n "${RESTORE_NOTIFICATION_WEBHOOK}" ]; then
    curl -X POST "${RESTORE_NOTIFICATION_WEBHOOK}" \
        -H "Content-Type: application/json" \
        -d "{\"text\": \"TalkToGitLab restore completed from: $BACKUP_FILE\"}" \
        2>/dev/null || log_warn "Notification failed"
fi

exit 0
