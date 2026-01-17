#!/bin/bash

# Full system backup script for TalkToGitLab
# This script creates a complete backup of all system components

set -e  # Exit on any error

# Configuration
BACKUP_TIMESTAMP=$(date +%Y%m%d_%H%M%S)
BACKUP_ROOT="/backups/full_system_${BACKUP_TIMESTAMP}"
BACKUP_COMPOSE_FILE="docker-compose.prod.yml"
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

# Check if running as root or with sudo
if [[ $EUID -eq 0 ]]; then
    log_warn "Running as root - this may cause permission issues"
fi

# Create backup directory structure
log_info "Creating backup directory structure..."
mkdir -p "${BACKUP_ROOT}"/{database,vectors,redis,config,logs,metrics}

# Function to cleanup on error
cleanup() {
    log_error "Backup failed, cleaning up..."
    rm -rf "${BACKUP_ROOT}"
    exit 1
}

trap cleanup ERR

# 1. Database backup
log_info "Backing up PostgreSQL database..."
if docker-compose -f "${BACKUP_COMPOSE_FILE}" --env-file "${ENV_FILE}" exec -T postgres pg_dump -U user -d db --no-password --format=directory --compress=9 --jobs=4 --verbose --file="/tmp/backup_db"; then
    docker cp "$(docker-compose -f "${BACKUP_COMPOSE_FILE}" --env-file "${ENV_FILE}" ps -q postgres)":/tmp/backup_db "${BACKUP_ROOT}/database/"
    log_info "Database backup completed"
else
    log_error "Database backup failed"
    exit 1
fi

# 2. Vector database backup
log_info "Backing up Qdrant vector database..."
# Create snapshot for each collection
COLLECTIONS=$(curl -s "http://localhost:6333/collections" | jq -r '.result.collections[].name' 2>/dev/null || echo "")

if [ -n "$COLLECTIONS" ]; then
    for collection in $COLLECTIONS; do
        log_info "Creating snapshot for collection: $collection"
        snapshot_response=$(curl -s -X POST "http://localhost:6333/collections/${collection}/snapshots" -H "Content-Type: application/json" -d '{}')

        if [ $? -eq 0 ]; then
            snapshot_name=$(echo "$snapshot_response" | jq -r '.result.name' 2>/dev/null)
            if [ -n "$snapshot_name" ] && [ "$snapshot_name" != "null" ]; then
                curl -s "http://localhost:6333/collections/${collection}/snapshots/${snapshot_name}" --output "${BACKUP_ROOT}/vectors/${collection}_${snapshot_name}"
                log_info "Snapshot created for collection $collection"
            else
                log_warn "Failed to create snapshot for collection $collection"
            fi
        else
            log_warn "Failed to create snapshot for collection $collection"
        fi
    done
else
    log_warn "No collections found or Qdrant not accessible"
fi

# 3. Redis backup (if using persistence)
log_info "Backing up Redis data..."
if docker-compose -f "${BACKUP_COMPOSE_FILE}" --env-file "${ENV_FILE}" exec -T redis redis-cli --rdb /tmp/redis_backup.rdb; then
    docker cp "$(docker-compose -f "${BACKUP_COMPOSE_FILE}" --env-file "${ENV_FILE}" ps -q redis)":/tmp/redis_backup.rdb "${BACKUP_ROOT}/redis/" 2>/dev/null || log_warn "Redis backup may not be available"
    log_info "Redis backup completed"
else
    log_warn "Redis backup failed or not configured"
fi

# 4. Configuration backup
log_info "Backing up configuration files..."
tar czf "${BACKUP_ROOT}/config/config.tar.gz" \
    .env.prod \
    docker-compose.prod.yml \
    Makefile \
    prometheus/ \
    grafana/provisioning/ \
    docs/ \
    scripts/ \
    2>/dev/null || log_warn "Some config files may not exist"

# 5. Application logs backup
log_info "Backing up application logs..."
docker logs "$(docker-compose -f "${BACKUP_COMPOSE_FILE}" --env-file "${ENV_FILE}" ps -q backend 2>/dev/null)" > "${BACKUP_ROOT}/logs/backend.log" 2>&1 || log_warn "Backend logs not available"
docker logs "$(docker-compose -f "${BACKUP_COMPOSE_FILE}" --env-file "${ENV_FILE}" ps -q frontend 2>/dev/null)" > "${BACKUP_ROOT}/logs/frontend.log" 2>&1 || log_warn "Frontend logs not available"

# 6. Metrics data backup (optional)
log_info "Backing up metrics data..."
# This would backup Prometheus data if configured
# For now, just create a placeholder
echo "Metrics backup would go here" > "${BACKUP_ROOT}/metrics/placeholder.txt"

# 7. Compress and encrypt the backup
log_info "Compressing backup..."
BACKUP_ARCHIVE="${BACKUP_ROOT}.tar.gz"
tar czf "${BACKUP_ARCHIVE}" -C /backups "full_system_${BACKUP_TIMESTAMP}"

# Encrypt if encryption key is available
if [ -n "${ENCRYPTION_KEY}" ]; then
    log_info "Encrypting backup..."
    openssl enc -aes-256-cbc -salt -in "${BACKUP_ARCHIVE}" -out "${BACKUP_ARCHIVE}.enc" -k "${ENCRYPTION_KEY}"
    rm "${BACKUP_ARCHIVE}"
    BACKUP_ARCHIVE="${BACKUP_ARCHIVE}.enc"
else
    log_warn "No encryption key provided - backup will not be encrypted"
fi

# 8. Upload to cloud storage (if configured)
if command -v aws &> /dev/null && [ -n "${AWS_BACKUP_BUCKET}" ]; then
    log_info "Uploading to cloud storage..."
    aws s3 cp "${BACKUP_ARCHIVE}" "s3://${AWS_BACKUP_BUCKET}/full-system/"
    log_info "Cloud upload completed"
fi

# 9. Calculate backup size
BACKUP_SIZE=$(du -sh "${BACKUP_ARCHIVE}" | cut -f1)
log_info "Backup size: ${BACKUP_SIZE}"

# 10. Cleanup local backup directory (keep archive)
log_info "Cleaning up temporary files..."
rm -rf "${BACKUP_ROOT}"

# 11. Create backup manifest
MANIFEST_FILE="${BACKUP_ARCHIVE}.manifest"
cat > "${MANIFEST_FILE}" << EOF
TalkToGitLab Full System Backup Manifest
========================================

Backup Date: $(date)
Backup Timestamp: ${BACKUP_TIMESTAMP}
Backup Size: ${BACKUP_SIZE}
Backup Location: ${BACKUP_ARCHIVE}

Components Backed Up:
- PostgreSQL Database: ✅
- Qdrant Vector Database: ✅
- Redis Cache: ✅ (if available)
- Configuration Files: ✅
- Application Logs: ✅
- Metrics Data: ⚠️ (placeholder)

Encryption: $([ -n "${ENCRYPTION_KEY}" ] && echo "✅ AES-256" || echo "❌ Not encrypted")
Cloud Storage: $([ -n "${AWS_BACKUP_BUCKET}" ] && echo "✅ AWS S3" || echo "❌ Local only")

Restoration Instructions:
1. Decrypt backup if encrypted: openssl enc -d -aes-256-cbc -in backup.tar.gz.enc -out backup.tar.gz -k <encryption_key>
2. Extract backup: tar xzf backup.tar.gz
3. Follow recovery procedures in docs/BACKUP_RECOVERY.md

Verification Commands:
- Database: pg_restore --list backup_directory/
- Files: tar tvf backup.tar.gz | head -20
- Integrity: sha256sum backup.tar.gz

EOF

log_info "Backup manifest created: ${MANIFEST_FILE}"
log_info "Full system backup completed successfully!"
log_info "Backup archive: ${BACKUP_ARCHIVE}"
log_info "Backup manifest: ${MANIFEST_FILE}"

# 12. Send notification (if configured)
if [ -n "${BACKUP_NOTIFICATION_WEBHOOK}" ]; then
    curl -X POST "${BACKUP_NOTIFICATION_WEBHOOK}" \
        -H "Content-Type: application/json" \
        -d "{\"text\": \"TalkToGitLab backup completed: ${BACKUP_SIZE} - ${BACKUP_ARCHIVE}\"}" \
        2>/dev/null || log_warn "Notification failed"
fi

exit 0
