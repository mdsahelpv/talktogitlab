# Backup and Disaster Recovery Procedures

Comprehensive backup and disaster recovery procedures for the TalkToGitLab AI Code Intelligence Platform.

## Table of Contents

- [Overview](#overview)
- [Backup Strategy](#backup-strategy)
- [Automated Backups](#automated-backups)
- [Manual Backup Procedures](#manual-backup-procedures)
- [Recovery Procedures](#recovery-procedures)
- [Disaster Recovery Plan](#disaster-recovery-plan)
- [Testing and Validation](#testing-and-validation)
- [Monitoring and Alerts](#monitoring-and-alerts)

## Overview

The backup and disaster recovery strategy ensures business continuity and data protection across all critical components of the TalkToGitLab platform.

### Recovery Objectives

- **RTO (Recovery Time Objective)**: 4 hours for critical services, 24 hours for non-critical
- **RPO (Recovery Point Objective)**: 1 hour for critical data, 24 hours for non-critical
- **Data Retention**: 7 years for audit logs, 1 year for operational data

### Critical Components

1. **PostgreSQL Database**: User data, repository metadata, audit logs
2. **Qdrant Vector Database**: Code embeddings and vector indexes
3. **Redis Cache**: Session data and temporary caches
4. **Application Configuration**: Environment variables and settings
5. **Monitoring Data**: Metrics and logs

## Backup Strategy

### Backup Types

#### 1. Full Backups
- **Frequency**: Weekly
- **Scope**: Complete database dumps, vector indexes, configuration
- **Retention**: 12 weeks
- **Storage**: Encrypted cloud storage

#### 2. Incremental Backups
- **Frequency**: Daily
- **Scope**: Database changes since last backup
- **Retention**: 30 days
- **Storage**: Local and cloud storage

#### 3. Continuous Backups
- **Frequency**: Real-time
- **Scope**: Database WAL files, critical logs
- **Retention**: 7 days
- **Storage**: Local storage with replication

### Storage Strategy

#### Primary Storage
- **Location**: Local NVMe storage with RAID 1
- **Encryption**: AES-256 at rest
- **Retention**: 90 days

#### Secondary Storage
- **Location**: AWS S3 with cross-region replication
- **Encryption**: AES-256 with customer-managed keys
- **Retention**: 7 years for compliance data, 1 year for operational

#### Tertiary Storage
- **Location**: AWS Glacier for long-term archival
- **Encryption**: AES-256
- **Retention**: 7+ years

## Automated Backups

### Database Backups

The system includes automated PostgreSQL backups using `pg_dump`:

```bash
# Daily backup script (runs at 2 AM)
#!/bin/bash
BACKUP_DIR="/backups/database"
DATE=$(date +%Y%m%d_%H%M%S)
BACKUP_FILE="${BACKUP_DIR}/talktogitlab_db_${DATE}.sql"

# Create backup
pg_dump -h postgres -U user -d db --no-password --format=custom --compress=9 --verbose > "${BACKUP_FILE}"

# Encrypt backup
openssl enc -aes-256-cbc -salt -in "${BACKUP_FILE}" -out "${BACKUP_FILE}.enc" -k "${ENCRYPTION_KEY}"

# Upload to S3
aws s3 cp "${BACKUP_FILE}.enc" "s3://talktogitlab-backups/database/"

# Cleanup local files older than 7 days
find "${BACKUP_DIR}" -name "*.sql*" -mtime +7 -delete
```

### Vector Database Backups

Qdrant provides built-in backup functionality:

```bash
# Create vector database snapshot
curl -X POST "http://qdrant:6333/collections/{collection_name}/snapshots" \
  -H "Content-Type: application/json" \
  -d '{}'

# List snapshots
curl "http://qdrant:6333/collections/{collection_name}/snapshots"

# Download snapshot
curl "http://qdrant:6333/collections/{collection_name}/snapshots/{snapshot_name}" \
  --output snapshot.tar
```

### Configuration Backups

Environment variables and configuration are backed up daily:

```bash
# Backup environment configuration
cp .env.prod .env.prod.backup.$(date +%Y%m%d)
tar czf config_backup_$(date +%Y%m%d).tar.gz \
  .env.prod \
  docker-compose.prod.yml \
  prometheus/prometheus.yml \
  grafana/provisioning/
```

### Monitoring Data Backups

Prometheus metrics are backed up weekly:

```bash
# Backup Prometheus data
docker run --rm \
  -v prometheus_data:/prometheus \
  -v $(pwd)/backups:/backups \
  alpine:latest \
  tar czf /backups/prometheus_$(date +%Y%m%d).tar.gz -C /prometheus .
```

## Manual Backup Procedures

### Emergency Database Backup

For immediate backup during maintenance or emergencies:

```bash
# Connect to database container
make shell-postgres

# Create manual backup
pg_dump -U user -d db --no-password --format=custom --compress=9 --file=/tmp/emergency_backup.sql

# Copy to host
docker cp talktogitlab_postgres_1:/tmp/emergency_backup.sql ./emergency_backup.sql
```

### Full System Backup

Complete system backup including all components:

```bash
#!/bin/bash
BACKUP_TIMESTAMP=$(date +%Y%m%d_%H%M%S)
BACKUP_ROOT="/backups/full_system_${BACKUP_TIMESTAMP}"

# Create backup directory structure
mkdir -p "${BACKUP_ROOT}"/{database,vectors,config,logs}

# Database backup
echo "Backing up database..."
pg_dump -h postgres -U user -d db --no-password --format=directory --compress=9 --jobs=4 --verbose \
  --file="${BACKUP_ROOT}/database/"

# Vector database backup
echo "Backing up vector database..."
curl -X POST "http://qdrant:6333/snapshots" -H "Content-Type: application/json" -d '{}' \
  | jq -r '.result.name' \
  | xargs -I {} curl "http://qdrant:6333/snapshots/{}" --output "${BACKUP_ROOT}/vectors/snapshot_{}.tar"

# Configuration backup
echo "Backing up configuration..."
tar czf "${BACKUP_ROOT}/config/config.tar.gz" \
  .env.prod \
  docker-compose.prod.yml \
  nginx.conf \
  prometheus/ \
  grafana/provisioning/

# Log backup
echo "Backing up logs..."
docker logs talktogitlab_backend_1 > "${BACKUP_ROOT}/logs/backend.log" 2>&1
docker logs talktogitlab_frontend_1 > "${BACKUP_ROOT}/logs/frontend.log" 2>&1

# Compress and encrypt
echo "Compressing and encrypting..."
tar czf "${BACKUP_ROOT}.tar.gz" -C /backups "full_system_${BACKUP_TIMESTAMP}"
openssl enc -aes-256-cbc -salt -in "${BACKUP_ROOT}.tar.gz" \
  -out "${BACKUP_ROOT}.tar.gz.enc" -k "${ENCRYPTION_KEY}"

# Upload to cloud storage
echo "Uploading to cloud storage..."
aws s3 cp "${BACKUP_ROOT}.tar.gz.enc" "s3://talktogitlab-backups/full-system/"

# Cleanup
rm -rf "${BACKUP_ROOT}" "${BACKUP_ROOT}.tar.gz"

echo "Full system backup completed: ${BACKUP_ROOT}.tar.gz.enc"
```

## Recovery Procedures

### Database Recovery

#### Point-in-Time Recovery

```bash
# Stop application
make prod-down

# Restore base backup
pg_restore -h postgres -U user -d db --no-password --format=custom --jobs=4 /backups/base_backup.sql

# Apply WAL files if needed
# (WAL files should be in pg_wal directory)

# Start application
make prod-up

# Verify recovery
make health-check
```

#### Complete Database Restore

```bash
# Create new database instance
docker run --name temp-postgres -e POSTGRES_PASSWORD=temp -d postgres:15

# Restore from backup
docker exec -i temp-postgres pg_restore -U postgres -d postgres --no-password --format=custom /backups/database_backup.sql

# Export and import to production
docker exec temp-postgres pg_dump -U postgres postgres --no-password --format=custom \
  | docker exec -i talktogitlab_postgres_1 pg_restore -U user -d db --no-password

# Cleanup
docker stop temp-postgres && docker rm temp-postgres
```

### Vector Database Recovery

```bash
# Stop Qdrant
docker stop talktogitlab_qdrant_1

# Restore from snapshot
curl -X POST "http://qdrant:6333/snapshots/restore" \
  -H "Content-Type: application/json" \
  -d "{\"snapshot_name\": \"snapshot_name.tar\"}"

# Start Qdrant
docker start talktogitlab_qdrant_1
```

### Application Recovery

#### Rolling Back Application Version

```bash
# List available images
docker images talktogitlab/backend

# Rollback to previous version
make prod-scale service=backend replicas=0
docker tag talktogitlab/backend:v1.0.0 talktogitlab/backend:latest
make prod-scale service=backend replicas=3
```

#### Full Application Restore

```bash
# Stop all services
make prod-down

# Restore configuration
tar xzf /backups/config_backup.tar.gz -C .

# Restore database
make db-restore file=/backups/database_backup.sql

# Restore vector data
# (Follow vector database recovery procedure)

# Start services
make prod-up

# Verify
make health-check
```

## Disaster Recovery Plan

### Disaster Scenarios

#### 1. Complete Data Center Failure

**Response Time**: Within 1 hour
**Recovery Time**: 4-8 hours

**Procedure**:
1. Activate secondary region resources
2. Restore from latest cross-region backup
3. Update DNS to point to secondary region
4. Verify service functionality
5. Notify stakeholders

#### 2. Database Corruption

**Response Time**: Within 30 minutes
**Recovery Time**: 2-4 hours

**Procedure**:
1. Stop all database write operations
2. Restore from latest backup
3. Apply WAL logs to reach consistent state
4. Verify data integrity
5. Resume operations

#### 3. Ransomware Attack

**Response Time**: Immediate
**Recovery Time**: 8-24 hours

**Procedure**:
1. Isolate affected systems
2. Activate incident response team
3. Restore from immutable backups
4. Perform security assessment
5. Implement additional security measures

### Communication Plan

#### Internal Communication
- Slack channels for real-time updates
- Email notifications for major incidents
- Status page for team visibility

#### External Communication
- Customer status page updates
- Email notifications for service degradation
- Social media updates for major outages

### Recovery Time Objectives by Severity

| Severity | Response Time | Recovery Time | Communication |
|----------|---------------|---------------|---------------|
| Critical | 15 minutes | 4 hours | Immediate |
| High | 1 hour | 8 hours | Within 1 hour |
| Medium | 4 hours | 24 hours | Within 4 hours |
| Low | 24 hours | 72 hours | Within 24 hours |

## Testing and Validation

### Backup Testing

#### Monthly Backup Verification

```bash
#!/bin/bash
# Monthly backup integrity test

BACKUP_FILE="/backups/database/talktogitlab_db_$(date +%Y%m%d)_*.sql.enc"

# Decrypt and test restore
openssl enc -d -aes-256-cbc -in "${BACKUP_FILE}" -out /tmp/backup_test.sql -k "${ENCRYPTION_KEY}"

# Test database restore
createdb -U user test_restore
pg_restore -U user -d test_restore --no-password /tmp/backup_test.sql

# Verify data integrity
psql -U user -d test_restore -c "SELECT COUNT(*) FROM users;"

# Cleanup
dropdb -U user test_restore
rm /tmp/backup_test.sql

echo "Backup verification completed successfully"
```

#### Quarterly Disaster Recovery Testing

1. **Preparation** (Week 1):
   - Schedule maintenance window
   - Prepare test environment
   - Notify stakeholders

2. **Execution** (Week 2):
   - Simulate disaster scenario
   - Execute recovery procedures
   - Measure recovery time

3. **Validation** (Week 2):
   - Verify data integrity
   - Test application functionality
   - Performance validation

4. **Reporting** (Week 3):
   - Document findings
   - Update procedures
   - Schedule next test

### Recovery Testing Checklist

- [ ] Database restore successful
- [ ] Application starts correctly
- [ ] API endpoints functional
- [ ] User authentication works
- [ ] Data integrity verified
- [ ] Performance meets requirements
- [ ] Monitoring systems operational

## Monitoring and Alerts

### Backup Monitoring

```yaml
# Prometheus alerting rules for backups
groups:
  - name: backup_alerts
    rules:
      - alert: BackupFailed
        expr: backup_success == 0
        for: 1h
        labels:
          severity: critical
        annotations:
          summary: "Backup job failed"
          description: "The automated backup job has failed for the last hour."

      - alert: BackupAgeHigh
        expr: (time() - backup_last_success) / 3600 > 25
        for: 1h
        labels:
          severity: warning
        annotations:
          summary: "Backup is too old"
          description: "The last successful backup is more than 25 hours old."
```

### Recovery Monitoring

- **RTO/RPO Metrics**: Track actual vs. target recovery times
- **Success Rates**: Monitor backup and restore success rates
- **Storage Usage**: Alert when backup storage exceeds thresholds
- **Test Results**: Track disaster recovery test outcomes

### Automated Reporting

Weekly backup reports include:
- Backup success/failure rates
- Storage utilization
- Recovery time metrics
- Test results summary
- Recommendations for improvements

## Security Considerations

### Encryption
- All backups encrypted with AES-256
- Customer-managed encryption keys
- Key rotation every 90 days

### Access Control
- Backup storage access restricted to administrators
- Multi-factor authentication required
- Audit logging of all backup operations

### Compliance
- GDPR compliance for EU data
- CCPA compliance for California data
- SOX compliance for financial controls
- Regular security assessments

## Maintenance Procedures

### Monthly Tasks
- Review backup success rates
- Test backup restoration
- Update backup scripts
- Rotate encryption keys

### Quarterly Tasks
- Full disaster recovery testing
- Review backup retention policies
- Update disaster recovery plan
- Security assessment of backup systems

### Annual Tasks
- Complete security audit
- Review insurance coverage
- Update business continuity plan
- Test regulatory compliance

---

*This document should be reviewed and updated quarterly to ensure continued effectiveness of backup and disaster recovery procedures.*
