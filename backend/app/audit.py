from datetime import datetime
from typing import Dict, Any, Optional, List
from sqlalchemy import Column, Integer, String, Text, DateTime, JSON, Index
from sqlalchemy.orm import Session
from fastapi import Request, Response
import json
import uuid
from contextvars import ContextVar

from .database import Base, get_db

# Context variable to store current user information for logging
current_user_context: ContextVar[Optional[Dict[str, Any]]] = ContextVar('current_user', default=None)


class AuditLog(Base):
    """Database model for audit logs."""
    __tablename__ = "audit_logs"

    id = Column(Integer, primary_key=True, index=True)
    log_id = Column(String(36), nullable=False, unique=True, index=True)  # UUID
    timestamp = Column(DateTime, nullable=False, default=datetime.utcnow, index=True)
    user_id = Column(String(255), nullable=True, index=True)
    username = Column(String(255), nullable=True)
    user_provider = Column(String(100), nullable=True)
    user_groups = Column(JSON, nullable=True)

    # Request information
    method = Column(String(10), nullable=False)
    path = Column(String(500), nullable=False)
    query_params = Column(JSON, nullable=True)
    request_body = Column(Text, nullable=True)  # Truncated/sanitized
    response_status = Column(Integer, nullable=True)
    response_size = Column(Integer, nullable=True)

    # Client information
    client_ip = Column(String(45), nullable=True)  # IPv4/IPv6
    user_agent = Column(String(500), nullable=True)

    # Operation details
    operation = Column(String(100), nullable=False, index=True)  # e.g., "auth.login", "repo.connect"
    resource_type = Column(String(50), nullable=True)  # e.g., "repository", "user"
    resource_id = Column(String(255), nullable=True)
    action = Column(String(50), nullable=False)  # e.g., "create", "read", "update", "delete"

    # Additional context
    metadata = Column(JSON, nullable=True)  # Additional operation-specific data
    severity = Column(String(20), nullable=False, default="info")  # info, warning, error, critical

    # Error information
    error_message = Column(Text, nullable=True)
    error_code = Column(String(50), nullable=True)

    # Performance metrics
    duration_ms = Column(Integer, nullable=True)

    # Indexes for performance
    __table_args__ = (
        Index('idx_audit_user_timestamp', 'user_id', 'timestamp'),
        Index('idx_audit_operation_timestamp', 'operation', 'timestamp'),
        Index('idx_audit_resource', 'resource_type', 'resource_id'),
        Index('idx_audit_severity_timestamp', 'severity', 'timestamp'),
    )


class AuditLogger:
    """Central audit logging service."""

    def __init__(self, db_session: Session):
        self.db = db_session

    def log_operation(
        self,
        operation: str,
        action: str,
        resource_type: Optional[str] = None,
        resource_id: Optional[str] = None,
        request: Optional[Request] = None,
        response: Optional[Response] = None,
        metadata: Optional[Dict[str, Any]] = None,
        severity: str = "info",
        error_message: Optional[str] = None,
        error_code: Optional[str] = None,
        duration_ms: Optional[int] = None
    ) -> str:
        """Log an operation with comprehensive context."""
        log_id = str(uuid.uuid4())

        # Get current user from context
        current_user = current_user_context.get()

        # Extract request information
        method = request.method if request else None
        path = str(request.url.path) if request else None
        query_params = dict(request.query_params) if request else None
        client_ip = self._get_client_ip(request)
        user_agent = request.headers.get("user-agent") if request else None

        # Sanitize and truncate request body
        request_body = self._sanitize_request_body(request)

        # Extract response information
        response_status = response.status_code if response else None
        response_size = len(response.body) if response and hasattr(response, 'body') else None

        # Create audit log entry
        audit_log = AuditLog(
            log_id=log_id,
            user_id=current_user.get("username") if current_user else None,
            username=current_user.get("name") if current_user else None,
            user_provider=current_user.get("provider") if current_user else None,
            user_groups=current_user.get("groups") if current_user else None,
            method=method,
            path=path,
            query_params=query_params,
            request_body=request_body,
            response_status=response_status,
            response_size=response_size,
            client_ip=client_ip,
            user_agent=user_agent,
            operation=operation,
            resource_type=resource_type,
            resource_id=resource_id,
            action=action,
            metadata=metadata,
            severity=severity,
            error_message=error_message,
            error_code=error_code,
            duration_ms=duration_ms
        )

        try:
            self.db.add(audit_log)
            self.db.commit()
        except Exception as e:
            # Log the error but don't fail the operation
            print(f"Audit logging error: {e}")
            self.db.rollback()

        return log_id

    def log_auth_event(
        self,
        event_type: str,
        user_id: Optional[str] = None,
        provider: Optional[str] = None,
        success: bool = True,
        error_message: Optional[str] = None,
        client_ip: Optional[str] = None,
        user_agent: Optional[str] = None
    ) -> str:
        """Log authentication-related events."""
        severity = "error" if not success else "info"

        return self.log_operation(
            operation=f"auth.{event_type}",
            action="authenticate" if success else "failed_auth",
            resource_type="user",
            resource_id=user_id,
            metadata={
                "provider": provider,
                "success": success,
                "event_type": event_type
            },
            severity=severity,
            error_message=error_message
        )

    def log_repo_access(
        self,
        repo_id: str,
        action: str,
        operation: str = "repo.access",
        metadata: Optional[Dict[str, Any]] = None
    ) -> str:
        """Log repository access events."""
        return self.log_operation(
            operation=operation,
            action=action,
            resource_type="repository",
            resource_id=repo_id,
            metadata=metadata
        )

    def log_query_event(
        self,
        query_type: str,
        repo_id: Optional[str] = None,
        metadata: Optional[Dict[str, Any]] = None
    ) -> str:
        """Log query and search events."""
        return self.log_operation(
            operation=f"query.{query_type}",
            action="search",
            resource_type="repository" if repo_id else None,
            resource_id=repo_id,
            metadata=metadata
        )

    def log_admin_action(
        self,
        action: str,
        resource_type: str,
        resource_id: Optional[str] = None,
        metadata: Optional[Dict[str, Any]] = None
    ) -> str:
        """Log administrative actions."""
        return self.log_operation(
            operation=f"admin.{action}",
            action=action,
            resource_type=resource_type,
            resource_id=resource_id,
            metadata=metadata,
            severity="warning" if action in ["delete", "disable"] else "info"
        )

    def _get_client_ip(self, request: Optional[Request]) -> Optional[str]:
        """Extract client IP address from request."""
        if not request:
            return None

        # Check for forwarded headers
        forwarded = request.headers.get("x-forwarded-for")
        if forwarded:
            return forwarded.split(",")[0].strip()

        real_ip = request.headers.get("x-real-ip")
        if real_ip:
            return real_ip

        # Fallback to direct client
        client = request.client
        return client.host if client else None

    def _sanitize_request_body(self, request: Optional[Request]) -> Optional[str]:
        """Sanitize and truncate request body for logging."""
        if not request:
            return None

        try:
            # Only log small, non-sensitive payloads
            if hasattr(request, '_body') and len(request._body) < 2048:
                body = request._body.decode('utf-8', errors='ignore')

                # Remove sensitive fields
                sensitive_fields = ['password', 'token', 'secret', 'key']
                if any(field in body.lower() for field in sensitive_fields):
                    return "[REDACTED - Contains sensitive data]"

                return body
        except:
            pass

        return None


class AuditManager:
    """High-level audit management with automatic session handling."""

    @staticmethod
    def get_logger() -> AuditLogger:
        """Get audit logger with database session."""
        db = get_db()
        return AuditLogger(db)

    @staticmethod
    def log_request_response(
        operation: str,
        action: str,
        request: Request,
        response: Response,
        start_time: datetime,
        **kwargs
    ) -> str:
        """Log a complete request-response cycle."""
        duration = int((datetime.utcnow() - start_time).total_seconds() * 1000)

        logger = AuditManager.get_logger()
        return logger.log_operation(
            operation=operation,
            action=action,
            request=request,
            response=response,
            duration_ms=duration,
            **kwargs
        )

    @staticmethod
    def query_logs(
        user_id: Optional[str] = None,
        operation: Optional[str] = None,
        resource_type: Optional[str] = None,
        resource_id: Optional[str] = None,
        severity: Optional[str] = None,
        start_date: Optional[datetime] = None,
        end_date: Optional[datetime] = None,
        limit: int = 100
    ) -> List[Dict[str, Any]]:
        """Query audit logs with filters."""
        db = get_db()
        try:
            query = db.query(AuditLog)

            if user_id:
                query = query.filter(AuditLog.user_id == user_id)
            if operation:
                query = query.filter(AuditLog.operation == operation)
            if resource_type:
                query = query.filter(AuditLog.resource_type == resource_type)
            if resource_id:
                query = query.filter(AuditLog.resource_id == resource_id)
            if severity:
                query = query.filter(AuditLog.severity == severity)
            if start_date:
                query = query.filter(AuditLog.timestamp >= start_date)
            if end_date:
                query = query.filter(AuditLog.timestamp <= end_date)

            logs = query.order_by(AuditLog.timestamp.desc()).limit(limit).all()

            return [
                {
                    "log_id": log.log_id,
                    "timestamp": log.timestamp.isoformat(),
                    "user_id": log.user_id,
                    "username": log.username,
                    "operation": log.operation,
                    "action": log.action,
                    "resource_type": log.resource_type,
                    "resource_id": log.resource_id,
                    "severity": log.severity,
                    "client_ip": log.client_ip,
                    "metadata": log.metadata,
                    "error_message": log.error_message,
                    "duration_ms": log.duration_ms
                }
                for log in logs
            ]
        finally:
            db.close()

    @staticmethod
    def get_audit_summary(
        start_date: Optional[datetime] = None,
        end_date: Optional[datetime] = None
    ) -> Dict[str, Any]:
        """Get audit summary statistics."""
        db = get_db()
        try:
            query = db.query(AuditLog)

            if start_date:
                query = query.filter(AuditLog.timestamp >= start_date)
            if end_date:
                query = query.filter(AuditLog.timestamp <= end_date)

            # Count by operation
            operations = db.query(
                AuditLog.operation,
                db.func.count(AuditLog.id)
            ).group_by(AuditLog.operation).all()

            # Count by severity
            severities = db.query(
                AuditLog.severity,
                db.func.count(AuditLog.id)
            ).group_by(AuditLog.severity).all()

            # Count by user
            users = db.query(
                AuditLog.user_id,
                db.func.count(AuditLog.id)
            ).filter(AuditLog.user_id.isnot(None)).group_by(AuditLog.user_id).all()

            total_logs = query.count()
            error_logs = query.filter(AuditLog.severity.in_(["error", "critical"])).count()

            return {
                "total_logs": total_logs,
                "error_logs": error_logs,
                "operations": dict(operations),
                "severities": dict(severities),
                "active_users": len(users),
                "period": {
                    "start": start_date.isoformat() if start_date else None,
                    "end": end_date.isoformat() if end_date else None
                }
            }
        finally:
            db.close()


# Global audit manager instance
audit_manager = AuditManager()
