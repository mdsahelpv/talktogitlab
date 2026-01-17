from fastapi import APIRouter, HTTPException, Depends, Query
from typing import List, Optional, Dict, Any
from datetime import datetime, timedelta
from pydantic import BaseModel

from ..audit import audit_manager, get_current_user
from ..routers.enterprise_auth import get_current_user as get_auth_user

router = APIRouter()

class AuditQueryRequest(BaseModel):
    user_id: Optional[str] = None
    operation: Optional[str] = None
    resource_type: Optional[str] = None
    resource_id: Optional[str] = None
    severity: Optional[str] = None
    start_date: Optional[datetime] = None
    end_date: Optional[datetime] = None
    limit: int = 100

class AuditSummaryRequest(BaseModel):
    start_date: Optional[datetime] = None
    end_date: Optional[datetime] = None

@router.post("/query")
async def query_audit_logs(
    request: AuditQueryRequest,
    current_user: Dict[str, Any] = Depends(get_auth_user)
) -> Dict[str, Any]:
    """Query audit logs with filtering."""
    try:
        # Check if user has admin permissions (simplified check)
        user_groups = current_user.get("groups", [])
        if "admin" not in user_groups and "auditor" not in user_groups:
            # Allow users to see their own logs
            if not request.user_id or request.user_id != current_user.get("username"):
                request.user_id = current_user.get("username")

        logs = audit_manager.query_logs(
            user_id=request.user_id,
            operation=request.operation,
            resource_type=request.resource_type,
            resource_id=request.resource_id,
            severity=request.severity,
            start_date=request.start_date,
            end_date=request.end_date,
            limit=request.limit
        )

        return {
            "logs": logs,
            "total": len(logs),
            "query": request.dict()
        }

    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to query audit logs: {str(e)}")

@router.post("/summary")
async def get_audit_summary(
    request: AuditSummaryRequest,
    current_user: Dict[str, Any] = Depends(get_auth_user)
) -> Dict[str, Any]:
    """Get audit summary statistics."""
    try:
        # Check permissions (admin/auditor only)
        user_groups = current_user.get("groups", [])
        if "admin" not in user_groups and "auditor" not in user_groups:
            raise HTTPException(
                status_code=403,
                detail="Access denied. Admin or auditor permissions required."
            )

        summary = audit_manager.get_audit_summary(
            start_date=request.start_date,
            end_date=request.end_date
        )

        return summary

    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to get audit summary: {str(e)}")

@router.get("/recent")
async def get_recent_audit_logs(
    limit: int = Query(50, ge=1, le=500),
    hours: int = Query(24, ge=1, le=168),  # Last 24 hours to 1 week
    current_user: Dict[str, Any] = Depends(get_auth_user)
) -> Dict[str, Any]:
    """Get recent audit logs for monitoring."""
    try:
        # Check permissions
        user_groups = current_user.get("groups", [])
        if "admin" not in user_groups and "auditor" not in user_groups:
            raise HTTPException(
                status_code=403,
                detail="Access denied. Admin or auditor permissions required."
            )

        end_date = datetime.utcnow()
        start_date = end_date - timedelta(hours=hours)

        logs = audit_manager.query_logs(
            start_date=start_date,
            end_date=end_date,
            limit=limit
        )

        return {
            "logs": logs,
            "period_hours": hours,
            "total": len(logs)
        }

    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to get recent logs: {str(e)}")

@router.get("/user/{user_id}")
async def get_user_audit_logs(
    user_id: str,
    limit: int = Query(100, ge=1, le=1000),
    current_user: Dict[str, Any] = Depends(get_auth_user)
) -> Dict[str, Any]:
    """Get audit logs for a specific user."""
    try:
        # Check permissions - users can see their own logs, admins can see all
        current_username = current_user.get("username")
        user_groups = current_user.get("groups", [])

        if user_id != current_username and "admin" not in user_groups and "auditor" not in user_groups:
            raise HTTPException(
                status_code=403,
                detail="Access denied. Can only view your own audit logs."
            )

        logs = audit_manager.query_logs(
            user_id=user_id,
            limit=limit
        )

        return {
            "user_id": user_id,
            "logs": logs,
            "total": len(logs)
        }

    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to get user logs: {str(e)}")

@router.get("/stats/daily")
async def get_daily_audit_stats(
    days: int = Query(7, ge=1, le=30),
    current_user: Dict[str, Any] = Depends(get_auth_user)
) -> Dict[str, Any]:
    """Get daily audit statistics for monitoring."""
    try:
        # Check permissions
        user_groups = current_user.get("groups", [])
        if "admin" not in user_groups and "auditor" not in user_groups:
            raise HTTPException(
                status_code=403,
                detail="Access denied. Admin or auditor permissions required."
            )

        stats = []
        end_date = datetime.utcnow().replace(hour=23, minute=59, second=59, microsecond=0)

        for i in range(days):
            day_end = end_date - timedelta(days=i)
            day_start = day_end.replace(hour=0, minute=0, second=0, microsecond=0)

            day_stats = audit_manager.get_audit_summary(
                start_date=day_start,
                end_date=day_end
            )

            stats.append({
                "date": day_start.date().isoformat(),
                "stats": day_stats
            })

        return {
            "daily_stats": stats,
            "days": days
        }

    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to get daily stats: {str(e)}")

@router.get("/alerts")
async def get_audit_alerts(
    hours: int = Query(24, ge=1, le=168),
    current_user: Dict[str, Any] = Depends(get_auth_user)
) -> Dict[str, Any]:
    """Get security alerts from audit logs."""
    try:
        # Check permissions
        user_groups = current_user.get("groups", [])
        if "admin" not in user_groups and "auditor" not in user_groups:
            raise HTTPException(
                status_code=403,
                detail="Access denied. Admin or auditor permissions required."
            )

        end_date = datetime.utcnow()
        start_date = end_date - timedelta(hours=hours)

        # Get error and critical logs
        error_logs = audit_manager.query_logs(
            severity="error",
            start_date=start_date,
            end_date=end_date,
            limit=100
        )

        critical_logs = audit_manager.query_logs(
            severity="critical",
            start_date=start_date,
            end_date=end_date,
            limit=50
        )

        # Get failed authentication attempts
        failed_auth = audit_manager.query_logs(
            operation="auth.login",
            severity="error",
            start_date=start_date,
            end_date=end_date,
            limit=100
        )

        alerts = []

        # Process failed auth attempts by IP
        ip_failures = {}
        for log in failed_auth:
            ip = log.get("client_ip", "unknown")
            if ip not in ip_failures:
                ip_failures[ip] = []
            ip_failures[ip].append(log)

        for ip, logs in ip_failures.items():
            if len(logs) >= 5:  # Threshold for alert
                alerts.append({
                    "type": "brute_force_attempt",
                    "severity": "high",
                    "description": f"Multiple failed login attempts from IP {ip}",
                    "count": len(logs),
                    "ip_address": ip,
                    "last_attempt": logs[-1]["timestamp"],
                    "logs": logs[-5:]  # Last 5 attempts
                })

        # Add critical errors
        for log in critical_logs:
            alerts.append({
                "type": "critical_error",
                "severity": "critical",
                "description": log.get("error_message", "Critical system error"),
                "operation": log["operation"],
                "user": log.get("username"),
                "timestamp": log["timestamp"]
            })

        return {
            "alerts": alerts,
            "period_hours": hours,
            "total_alerts": len(alerts),
            "error_logs_count": len(error_logs),
            "critical_logs_count": len(critical_logs),
            "failed_auth_count": len(failed_auth)
        }

    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to get audit alerts: {str(e)}")
