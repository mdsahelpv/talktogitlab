from fastapi import APIRouter, HTTPException, Depends, Query, BackgroundTasks
from sqlalchemy.orm import Session
from typing import List, Optional, Dict, Any
from pydantic import BaseModel
from datetime import datetime, timedelta
import uuid
import json
import os

from ..database import get_db, db_manager, DataRetentionPolicy, ComplianceSettings, DataDeletionRequest, DataExportRequest, User, AuditLog
from ..rbac import require_permission, get_current_user_with_permissions
from ..audit import audit_manager

router = APIRouter()

# Pydantic models for API requests/responses
class RetentionPolicyCreate(BaseModel):
    name: str
    display_name: Optional[str] = None
    description: Optional[str] = None
    data_type: str
    retention_days: Optional[int] = None
    retention_months: Optional[int] = None
    retention_years: Optional[int] = None
    deletion_method: str = "hard_delete"
    auto_delete: bool = True
    organization_id: Optional[int] = None
    legal_hold: bool = False
    compliance_frameworks: Optional[List[str]] = None
    settings: Optional[Dict[str, Any]] = None

class RetentionPolicyUpdate(BaseModel):
    display_name: Optional[str] = None
    description: Optional[str] = None
    retention_days: Optional[int] = None
    retention_months: Optional[int] = None
    retention_years: Optional[int] = None
    deletion_method: Optional[str] = None
    auto_delete: Optional[bool] = None
    legal_hold: Optional[bool] = None
    compliance_frameworks: Optional[List[str]] = None
    is_active: Optional[bool] = None
    settings: Optional[Dict[str, Any]] = None

class RetentionPolicyResponse(BaseModel):
    id: int
    name: str
    display_name: Optional[str]
    description: Optional[str]
    data_type: str
    retention_days: Optional[int]
    retention_months: Optional[int]
    retention_years: Optional[int]
    deletion_method: str
    auto_delete: bool
    organization_id: Optional[int]
    is_system_policy: bool
    legal_hold: bool
    compliance_frameworks: Optional[List[str]]
    is_active: bool
    created_by: Optional[str]
    created_at: datetime
    updated_at: datetime

class ComplianceSettingsUpdate(BaseModel):
    gdpr_enabled: Optional[bool] = None
    ccpa_enabled: Optional[bool] = None
    hipaa_enabled: Optional[bool] = None
    sox_enabled: Optional[bool] = None
    custom_frameworks: Optional[List[Dict[str, Any]]] = None
    data_processing_agreement: Optional[str] = None
    privacy_policy_url: Optional[str] = None
    terms_of_service_url: Optional[str] = None
    allow_data_export: Optional[bool] = None
    allow_data_deletion: Optional[bool] = None
    allow_data_portability: Optional[bool] = None
    consent_required: Optional[bool] = None
    anonymize_ip_addresses: Optional[bool] = None
    anonymize_user_agents: Optional[bool] = None
    limit_data_collection: Optional[bool] = None
    audit_data_access: Optional[bool] = None
    generate_compliance_reports: Optional[bool] = None
    report_frequency: Optional[str] = None
    data_breach_notification_enabled: Optional[bool] = None
    breach_notification_emails: Optional[List[str]] = None
    legal_hold_enabled: Optional[bool] = None
    legal_hold_contact: Optional[str] = None
    is_active: Optional[bool] = None
    settings: Optional[Dict[str, Any]] = None

class ComplianceSettingsResponse(BaseModel):
    id: int
    organization_id: Optional[int]
    gdpr_enabled: bool
    ccpa_enabled: bool
    hipaa_enabled: bool
    sox_enabled: bool
    custom_frameworks: Optional[List[Dict[str, Any]]]
    data_processing_agreement: Optional[str]
    privacy_policy_url: Optional[str]
    terms_of_service_url: Optional[str]
    allow_data_export: bool
    allow_data_deletion: bool
    allow_data_portability: bool
    consent_required: bool
    anonymize_ip_addresses: bool
    anonymize_user_agents: bool
    limit_data_collection: bool
    audit_data_access: bool
    generate_compliance_reports: bool
    report_frequency: Optional[str]
    data_breach_notification_enabled: bool
    breach_notification_emails: Optional[List[str]]
    legal_hold_enabled: bool
    legal_hold_contact: Optional[str]
    is_active: bool
    created_by: Optional[str]
    created_at: datetime
    updated_at: datetime

class DataDeletionRequestCreate(BaseModel):
    request_type: str = "deletion"  # deletion, anonymization
    legal_basis: Optional[str] = None
    justification: Optional[str] = None
    priority: str = "normal"
    data_types: Optional[List[str]] = None
    exclude_data_types: Optional[List[str]] = None
    settings: Optional[Dict[str, Any]] = None

class DataDeletionRequestResponse(BaseModel):
    request_id: str
    user_id: str
    organization_id: Optional[int]
    request_type: str
    legal_basis: Optional[str]
    justification: Optional[str]
    status: str
    priority: str
    approved_by: Optional[str]
    approved_at: Optional[datetime]
    completed_at: Optional[datetime]
    data_types: Optional[List[str]]
    exclude_data_types: Optional[List[str]]
    error_message: Optional[str]
    retry_count: int
    created_at: datetime
    updated_at: datetime

class DataExportRequestCreate(BaseModel):
    format: str = "json"
    data_types: Optional[List[str]] = None
    date_range_start: Optional[datetime] = None
    date_range_end: Optional[datetime] = None
    priority: str = "normal"
    settings: Optional[Dict[str, Any]] = None

class DataExportRequestResponse(BaseModel):
    request_id: str
    user_id: str
    organization_id: Optional[int]
    format: str
    data_types: Optional[List[str]]
    date_range_start: Optional[datetime]
    date_range_end: Optional[datetime]
    status: str
    priority: str
    file_path: Optional[str]
    file_size: Optional[int]
    download_url: Optional[str]
    expires_at: Optional[datetime]
    completed_at: Optional[datetime]
    error_message: Optional[str]
    retry_count: int
    created_at: datetime
    updated_at: datetime

# Helper functions
def retention_policy_to_response(policy: DataRetentionPolicy) -> RetentionPolicyResponse:
    """Convert DataRetentionPolicy model to response."""
    return RetentionPolicyResponse(
        id=policy.id,
        name=policy.name,
        display_name=policy.display_name,
        description=policy.description,
        data_type=policy.data_type,
        retention_days=policy.retention_days,
        retention_months=policy.retention_months,
        retention_years=policy.retention_years,
        deletion_method=policy.deletion_method,
        auto_delete=policy.auto_delete,
        organization_id=policy.organization_id,
        is_system_policy=policy.is_system_policy,
        legal_hold=policy.legal_hold,
        compliance_frameworks=policy.compliance_frameworks,
        is_active=policy.is_active,
        created_by=policy.created_by,
        created_at=policy.created_at,
        updated_at=policy.updated_at
    )

def compliance_settings_to_response(settings: ComplianceSettings) -> ComplianceSettingsResponse:
    """Convert ComplianceSettings model to response."""
    return ComplianceSettingsResponse(
        id=settings.id,
        organization_id=settings.organization_id,
        gdpr_enabled=settings.gdpr_enabled,
        ccpa_enabled=settings.ccpa_enabled,
        hipaa_enabled=settings.hipaa_enabled,
        sox_enabled=settings.sox_enabled,
        custom_frameworks=settings.custom_frameworks,
        data_processing_agreement=settings.data_processing_agreement,
        privacy_policy_url=settings.privacy_policy_url,
        terms_of_service_url=settings.terms_of_service_url,
        allow_data_export=settings.allow_data_export,
        allow_data_deletion=settings.allow_data_deletion,
        allow_data_portability=settings.allow_data_portability,
        consent_required=settings.consent_required,
        anonymize_ip_addresses=settings.anonymize_ip_addresses,
        anonymize_user_agents=settings.anonymize_user_agents,
        limit_data_collection=settings.limit_data_collection,
        audit_data_access=settings.audit_data_access,
        generate_compliance_reports=settings.generate_compliance_reports,
        report_frequency=settings.report_frequency,
        data_breach_notification_enabled=settings.data_breach_notification_enabled,
        breach_notification_emails=settings.breach_notification_emails,
        legal_hold_enabled=settings.legal_hold_enabled,
        legal_hold_contact=settings.legal_hold_contact,
        is_active=settings.is_active,
        created_by=settings.created_by,
        created_at=settings.created_at,
        updated_at=settings.updated_at
    )

def deletion_request_to_response(request: DataDeletionRequest) -> DataDeletionRequestResponse:
    """Convert DataDeletionRequest model to response."""
    return DataDeletionRequestResponse(
        request_id=request.request_id,
        user_id=request.user_id,
        organization_id=request.organization_id,
        request_type=request.request_type,
        legal_basis=request.legal_basis,
        justification=request.justification,
        status=request.status,
        priority=request.priority,
        approved_by=request.approved_by,
        approved_at=request.approved_at,
        completed_at=request.completed_at,
        data_types=request.data_types,
        exclude_data_types=request.exclude_data_types,
        error_message=request.error_message,
        retry_count=request.retry_count,
        created_at=request.created_at,
        updated_at=request.updated_at
    )

def export_request_to_response(request: DataExportRequest) -> DataExportRequestResponse:
    """Convert DataExportRequest model to response."""
    return DataExportRequestResponse(
        request_id=request.request_id,
        user_id=request.user_id,
        organization_id=request.organization_id,
        format=request.format,
        data_types=request.data_types,
        date_range_start=request.date_range_start,
        date_range_end=request.date_range_end,
        status=request.status,
        priority=request.priority,
        file_path=request.file_path,
        file_size=request.file_size,
        download_url=request.download_url,
        expires_at=request.expires_at,
        completed_at=request.completed_at,
        error_message=request.error_message,
        retry_count=request.retry_count,
        created_at=request.created_at,
        updated_at=request.updated_at
    )

# Background tasks
async def process_data_deletion(request_id: str):
    """Background task to process data deletion request."""
    try:
        # Get the request
        request = db_manager.get_deletion_request(request_id)
        if not request or request.status != "approved":
            return

        # Update status to processing
        db_manager.update_deletion_request_status(request_id, "processing")

        # Process deletion based on data types
        data_types = request.data_types or ["all"]
        user_id = request.user_id

        # Delete user data based on types
        deleted_items = 0

        if "audit_logs" in data_types or "all" in data_types:
            # Delete audit logs for this user
            audit_logs = db.query(AuditLog).filter(AuditLog.user_id == user_id).all()
            for log in audit_logs:
                db.delete(log)
            deleted_items += len(audit_logs)

        if "user_data" in data_types or "all" in data_types:
            # Anonymize or delete user data
            user = db_manager.get_user(user_id)
            if user:
                # Instead of deleting, anonymize the user
                user.email = f"deleted-{user_id}@anonymous.local"
                user.username = f"deleted-{user_id}"
                user.name = "Deleted User"
                user.avatar_url = None
                user.provider_data = None
                user.preferences = None
                user.is_active = False
                db.commit()
                deleted_items += 1

        # Add more data type deletions as needed...

        # Mark as completed
        db_manager.update_deletion_request_status(
            request_id,
            "completed",
            completed_at=datetime.utcnow()
        )

        # Audit the deletion
        audit_manager.log_operation(
            operation="compliance.deletion.completed",
            action="delete",
            resource_type="user_data",
            resource_id=user_id,
            metadata={
                "request_id": request_id,
                "deleted_items": deleted_items,
                "data_types": data_types
            }
        )

    except Exception as e:
        # Mark as failed
        db_manager.update_deletion_request_status(
            request_id,
            "failed",
            error_message=str(e)
        )

async def process_data_export(request_id: str):
    """Background task to process data export request."""
    try:
        # Get the request
        request = db_manager.get_export_request(request_id)
        if not request:
            return

        # Update status to processing
        db_manager.update_export_request_status(request_id, "processing")

        user_id = request.user_id
        data_types = request.data_types or ["all"]
        format_type = request.format

        # Collect user data
        export_data = {
            "export_request_id": request_id,
            "user_id": user_id,
            "exported_at": datetime.utcnow().isoformat(),
            "data_types": data_types,
            "data": {}
        }

        if "user_profile" in data_types or "all" in data_types:
            user = db_manager.get_user(user_id)
            if user:
                export_data["data"]["user_profile"] = {
                    "id": user.id,
                    "email": user.email,
                    "username": user.username,
                    "name": user.name,
                    "provider": user.provider,
                    "created_at": user.created_at.isoformat() if user.created_at else None,
                    "last_login": user.last_login.isoformat() if user.last_login else None
                }

        if "audit_logs" in data_types or "all" in data_types:
            audit_logs = audit_manager.query_logs(user_id=user_id, limit=1000)
            export_data["data"]["audit_logs"] = audit_logs

        # Add more data types as needed...

        # Save to file
        export_dir = os.path.join(os.getcwd(), "exports")
        os.makedirs(export_dir, exist_ok=True)

        file_path = os.path.join(export_dir, f"export_{request_id}.{format_type}")
        file_size = 0

        if format_type == "json":
            with open(file_path, 'w') as f:
                json.dump(export_data, f, indent=2, default=str)
            file_size = os.path.getsize(file_path)
        else:
            # Handle other formats
            with open(file_path, 'w') as f:
                json.dump(export_data, f, indent=2, default=str)
            file_size = os.path.getsize(file_path)

        # Generate download URL (temporary, expires in 7 days)
        download_url = f"/api/v1/compliance/exports/{request_id}/download"
        expires_at = datetime.utcnow() + timedelta(days=7)

        # Update request
        db_manager.update_export_request_status(
            request_id,
            "completed",
            file_path=file_path,
            file_size=file_size,
            download_url=download_url,
            expires_at=expires_at,
            completed_at=datetime.utcnow()
        )

        # Audit the export
        audit_manager.log_operation(
            operation="compliance.export.completed",
            action="export",
            resource_type="user_data",
            resource_id=user_id,
            metadata={
                "request_id": request_id,
                "format": format_type,
                "file_size": file_size,
                "data_types": data_types
            }
        )

    except Exception as e:
        # Mark as failed
        db_manager.update_export_request_status(
            request_id,
            "failed",
            error_message=str(e)
        )

# Retention Policy Endpoints
@router.post("/retention-policies", response_model=RetentionPolicyResponse)
async def create_retention_policy(
    policy_data: RetentionPolicyCreate,
    current_user: Dict[str, Any] = Depends(get_current_user_with_permissions),
    db: Session = Depends(get_db)
):
    """Create a new data retention policy."""
    # Check permissions
    user_id = current_user["user_id"]
    permissions = current_user.get("permissions", set())

    if not (
        "admin:system" in permissions or
        "admin:users" in permissions or
        "org:manage" in permissions
    ):
        raise HTTPException(status_code=403, detail="Insufficient permissions")

    # Check if policy name already exists
    existing_policy = db_manager.get_retention_policy_by_name(policy_data.name)
    if existing_policy:
        raise HTTPException(status_code=400, detail="Policy name already exists")

    # Create policy
    policy_dict = policy_data.dict()
    policy_dict["created_by"] = user_id

    policy = db_manager.create_retention_policy(policy_dict)

    return retention_policy_to_response(policy)

@router.get("/retention-policies", response_model=List[RetentionPolicyResponse])
async def list_retention_policies(
    data_type: Optional[str] = None,
    organization_id: Optional[int] = None,
    skip: int = Query(0, ge=0),
    limit: int = Query(100, ge=1, le=1000),
    current_user: Dict[str, Any] = Depends(get_current_user_with_permissions),
    db: Session = Depends(get_db)
):
    """List retention policies."""
    # Check permissions
    permissions = current_user.get("permissions", set())

    if not (
        "admin:system" in permissions or
        "admin:users" in permissions or
        "org:manage" in permissions
    ):
        raise HTTPException(status_code=403, detail="Insufficient permissions")

    # Query policies
    query = db.query(DataRetentionPolicy)

    if data_type:
        query = query.filter(DataRetentionPolicy.data_type == data_type)

    if organization_id is not None:
        query = query.filter(DataRetentionPolicy.organization_id == organization_id)
    else:
        # Include global policies
        query = query.filter(DataRetentionPolicy.organization_id.is_(None))

    policies = query.filter(DataRetentionPolicy.is_active == True)\
                   .offset(skip)\
                   .limit(limit)\
                   .all()

    return [retention_policy_to_response(policy) for policy in policies]

@router.get("/retention-policies/{policy_id}", response_model=RetentionPolicyResponse)
async def get_retention_policy(
    policy_id: int,
    current_user: Dict[str, Any] = Depends(get_current_user_with_permissions),
    db: Session = Depends(get_db)
):
    """Get retention policy details."""
    # Check permissions
    permissions = current_user.get("permissions", set())

    if not (
        "admin:system" in permissions or
        "admin:users" in permissions or
        "org:manage" in permissions
    ):
        raise HTTPException(status_code=403, detail="Insufficient permissions")

    policy = db_manager.get_retention_policy(policy_id)
    if not policy:
        raise HTTPException(status_code=404, detail="Retention policy not found")

    return retention_policy_to_response(policy)

@router.put("/retention-policies/{policy_id}", response_model=RetentionPolicyResponse)
async def update_retention_policy(
    policy_id: int,
    policy_update: RetentionPolicyUpdate,
    current_user: Dict[str, Any] = Depends(get_current_user_with_permissions),
    db: Session = Depends(get_db)
):
    """Update retention policy."""
    # Check permissions
    permissions = current_user.get("permissions", set())

    if not (
        "admin:system" in permissions or
        "admin:users" in permissions or
        "org:manage" in permissions
    ):
        raise HTTPException(status_code=403, detail="Insufficient permissions")

    policy = db_manager.get_retention_policy(policy_id)
    if not policy:
        raise HTTPException(status_code=404, detail="Retention policy not found")

    # Update policy
    update_data = policy_update.dict(exclude_unset=True)
    success = db_manager.update_retention_policy(policy_id, **update_data)

    if not success:
        raise HTTPException(status_code=500, detail="Failed to update retention policy")

    # Refresh and return
    policy = db_manager.get_retention_policy(policy_id)
    return retention_policy_to_response(policy)

@router.delete("/retention-policies/{policy_id}")
async def delete_retention_policy(
    policy_id: int,
    current_user: Dict[str, Any] = Depends(get_current_user_with_permissions),
    db: Session = Depends(get_db)
):
    """Delete retention policy."""
    # Check permissions
    permissions = current_user.get("permissions", set())

    if not (
        "admin:system" in permissions or
        "admin:users" in permissions
    ):
        raise HTTPException(status_code=403, detail="Insufficient permissions")

    policy = db_manager.get_retention_policy(policy_id)
    if not policy:
        raise HTTPException(status_code=404, detail="Retention policy not found")

    if policy.is_system_policy:
        raise HTTPException(status_code=400, detail="Cannot delete system policies")

    success = db_manager.delete_retention_policy(policy_id)
    if not success:
        raise HTTPException(status_code=500, detail="Failed to delete retention policy")

    return {"message": "Retention policy deleted successfully"}

# Compliance Settings Endpoints
@router.get("/settings", response_model=ComplianceSettingsResponse)
async def get_compliance_settings(
    organization_id: Optional[int] = None,
    current_user: Dict[str, Any] = Depends(get_current_user_with_permissions),
    db: Session = Depends(get_db)
):
    """Get compliance settings."""
    # Check permissions
    user_id = current_user["user_id"]
    permissions = current_user.get("permissions", set())

    if not (
        "admin:system" in permissions or
        "admin:users" in permissions or
        (organization_id and "org:manage" in permissions)
    ):
        raise HTTPException(status_code=403, detail="Insufficient permissions")

    settings = db_manager.get_compliance_settings(organization_id)
    if not settings:
        # Return default settings
        settings = ComplianceSettings(organization_id=organization_id)

    return compliance_settings_to_response(settings)

@router.put("/settings", response_model=ComplianceSettingsResponse)
async def update_compliance_settings(
    settings_update: ComplianceSettingsUpdate,
    organization_id: Optional[int] = None,
    current_user: Dict[str, Any] = Depends(get_current_user_with_permissions),
    db: Session = Depends(get_db)
):
    """Update compliance settings."""
    # Check permissions
    user_id = current_user["user_id"]
    permissions = current_user.get("permissions", set())

    if not (
        "admin:system" in permissions or
        "admin:users" in permissions or
        (organization_id and "org:manage" in permissions)
    ):
        raise HTTPException(status_code=403, detail="Insufficient permissions")

    # Update settings
    settings_dict = settings_update.dict(exclude_unset=True)
    settings_dict["organization_id"] = organization_id
    settings_dict["created_by"] = user_id

    settings = db_manager.create_or_update_compliance_settings(settings_dict)

    return compliance_settings_to_response(settings)

# Data Subject Rights Endpoints (GDPR, CCPA compliance)
@router.post("/data-deletion", response_model=DataDeletionRequestResponse)
async def request_data_deletion(
    request_data: DataDeletionRequestCreate,
    background_tasks: BackgroundTasks,
    current_user: Dict[str, Any] = Depends(get_current_user_with_permissions),
    db: Session = Depends(get_db)
):
    """Request deletion of user data (GDPR right to be forgotten)."""
    user_id = current_user["user_id"]

    # Check if compliance allows data deletion
    org_id = None
    user = db_manager.get_user(user_id)
    if user and user.organization_id:
        org_id = user.organization_id

    settings = db_manager.get_compliance_settings(org_id)
    if settings and not settings.allow_data_deletion:
        raise HTTPException(status_code=403, detail="Data deletion not allowed by organization policy")

    # Create deletion request
    request_dict = request_data.dict()
    request_dict["request_id"] = str(uuid.uuid4())
    request_dict["user_id"] = user_id
    request_dict["organization_id"] = org_id

    request = db_manager.create_deletion_request(request_dict)

    # If auto-approval is enabled for low-risk requests, approve immediately
    if request.priority == "low" and settings and settings.gdpr_enabled:
        db_manager.update_deletion_request_status(
            request.request_id,
            "approved",
            approved_by="system",
            approved_at=datetime.utcnow()
        )
        # Process in background
        background_tasks.add_task(process_data_deletion, request.request_id)

    # Audit the request
    audit_manager.log_operation(
        operation="compliance.deletion.requested",
        action="request",
        resource_type="user_data",
        resource_id=user_id,
        metadata={
            "request_id": request.request_id,
            "request_type": request.request_type,
            "legal_basis": request.legal_basis
        }
    )

    return deletion_request_to_response(request)

@router.get("/data-deletion/{request_id}", response_model=DataDeletionRequestResponse)
async def get_data_deletion_request(
    request_id: str,
    current_user: Dict[str, Any] = Depends(get_current_user_with_permissions),
    db: Session = Depends(get_db)
):
    """Get data deletion request status."""
    user_id = current_user["user_id"]
    permissions = current_user.get("permissions", set())

    request = db_manager.get_deletion_request(request_id)
    if not request:
        raise HTTPException(status_code=404, detail="Deletion request not found")

    # Check permissions - user can see their own requests, admins can see all
    if not (
        request.user_id == user_id or
        "admin:system" in permissions or
        "admin:users" in permissions
    ):
        raise HTTPException(status_code=403, detail="Access denied")

    return deletion_request_to_response(request)

@router.post("/data-export", response_model=DataExportRequestResponse)
async def request_data_export(
    request_data: DataExportRequestCreate,
    background_tasks: BackgroundTasks,
    current_user: Dict[str, Any] = Depends(get_current_user_with_permissions),
    db: Session = Depends(get_db)
):
    """Request export of user data (GDPR data portability)."""
    user_id = current_user["user_id"]

    # Check if compliance allows data export
    org_id = None
    user = db_manager.get_user(user_id)
    if user and user.organization_id:
        org_id = user.organization_id

    settings = db_manager.get_compliance_settings(org_id)
    if settings and not settings.allow_data_export:
        raise HTTPException(status_code=403, detail="Data export not allowed by organization policy")

    # Create export request
    request_dict = request_data.dict()
    request_dict["request_id"] = str(uuid.uuid4())
    request_dict["user_id"] = user_id
    request_dict["organization_id"] = org_id

    request = db_manager.create_export_request(request_dict)

    # Process in background
    background_tasks.add_task(process_data_export, request.request_id)

    # Audit the request
    audit_manager.log_operation(
        operation="compliance.export.requested",
        action="request",
        resource_type="user_data",
        resource_id=user_id,
        metadata={
            "request_id": request.request_id,
            "format": request.format,
            "data_types": request.data_types
        }
    )

    return export_request_to_response(request)

@router.get("/data-export/{request_id}", response_model=DataExportRequestResponse)
async def get_data_export_request(
    request_id: str,
    current_user: Dict[str, Any] = Depends(get_current_user_with_permissions),
    db: Session = Depends(get_db)
):
    """Get data export request status."""
    user_id = current_user["user_id"]
    permissions = current_user.get("permissions", set())

    request = db_manager.get_export_request(request_id)
    if not request:
        raise HTTPException(status_code=404, detail="Export request not found")

    # Check permissions - user can see their own requests, admins can see all
    if not (
        request.user_id == user_id or
        "admin:system" in permissions or
        "admin:users" in permissions
    ):
        raise HTTPException(status_code=403, detail="Access denied")

    return export_request_to_response(request)

@router.get("/exports/{request_id}/download")
async def download_data_export(
    request_id: str,
    current_user: Dict[str, Any] = Depends(get_current_user_with_permissions),
    db: Session = Depends(get_db)
):
    """Download exported data file."""
    user_id = current_user["user_id"]
    permissions = current_user.get("permissions", set())

    request = db_manager.get_export_request(request_id)
    if not request:
        raise HTTPException(status_code=404, detail="Export request not found")

    # Check permissions
    if not (
        request.user_id == user_id or
        "admin:system" in permissions or
        "admin:users" in permissions
    ):
        raise HTTPException(status_code=403, detail="Access denied")

    if request.status != "completed" or not request.file_path:
        raise HTTPException(status_code=404, detail="Export not ready or file not found")

    # Check if download URL has expired
    if request.expires_at and request.expires_at < datetime.utcnow():
        raise HTTPException(status_code=410, detail="Download link has expired")

    # Check if file exists
    if not os.path.exists(request.file_path):
        raise HTTPException(status_code=404, detail="Export file not found")

    # Return file
    from fastapi.responses import FileResponse
    return FileResponse(
        path=request.file_path,
        filename=f"data_export_{request_id}.{request.format}",
        media_type="application/octet-stream"
    )

# Administrative endpoints for processing requests
@router.get("/admin/data-deletion-requests", response_model=List[DataDeletionRequestResponse])
async def list_data_deletion_requests(
    status: Optional[str] = None,
    organization_id: Optional[int] = None,
    skip: int = Query(0, ge=0),
    limit: int = Query(100, ge=1, le=1000),
    current_user: Dict[str, Any] = Depends(get_current_user_with_permissions),
    db: Session = Depends(get_db)
):
    """List data deletion requests (admin only)."""
    # Check permissions
    permissions = current_user.get("permissions", set())

    if not (
        "admin:system" in permissions or
        "admin:users" in permissions
    ):
        raise HTTPException(status_code=403, detail="Insufficient permissions")

    # Query requests
    query = db.query(DataDeletionRequest)

    if status:
        query = query.filter(DataDeletionRequest.status == status)

    if organization_id:
        query = query.filter(DataDeletionRequest.organization_id == organization_id)

    requests = query.order_by(DataDeletionRequest.created_at.desc())\
                   .offset(skip)\
                   .limit(limit)\
                   .all()

    return [deletion_request_to_response(request) for request in requests]

@router.post("/admin/data-deletion-requests/{request_id}/approve")
async def approve_data_deletion_request(
    request_id: str,
    background_tasks: BackgroundTasks,
    current_user: Dict[str, Any] = Depends(get_current_user_with_permissions),
    db: Session = Depends(get_db)
):
    """Approve a data deletion request (admin only)."""
    # Check permissions
    permissions = current_user.get("permissions", set())

    if not (
        "admin:system" in permissions or
        "admin:users" in permissions
    ):
        raise HTTPException(status_code=403, detail="Insufficient permissions")

    user_id = current_user["user_id"]

    request = db_manager.get_deletion_request(request_id)
    if not request:
        raise HTTPException(status_code=404, detail="Deletion request not found")

    if request.status != "pending":
        raise HTTPException(status_code=400, detail="Request is not in pending status")

    # Approve the request
    success = db_manager.update_deletion_request_status(
        request_id,
        "approved",
        approved_by=user_id,
        approved_at=datetime.utcnow()
    )

    if not success:
        raise HTTPException(status_code=500, detail="Failed to approve deletion request")

    # Process in background
    background_tasks.add_task(process_data_deletion, request_id)

    # Audit the approval
    audit_manager.log_operation(
        operation="compliance.deletion.approved",
        action="approve",
        resource_type="user_data",
        resource_id=request.user_id,
        metadata={
            "request_id": request_id,
            "approved_by": user_id
        }
    )

    return {"message": "Deletion request approved and processing started"}

@router.post("/admin/data-deletion-requests/{request_id}/reject")
async def reject_data_deletion_request(
    request_id: str,
    rejection_reason: Optional[str] = None,
    current_user: Dict[str, Any] = Depends(get_current_user_with_permissions),
    db: Session = Depends(get_db)
):
    """Reject a data deletion request (admin only)."""
    # Check permissions
    permissions = current_user.get("permissions", set())

    if not (
        "admin:system" in permissions or
        "admin:users" in permissions
    ):
        raise HTTPException(status_code=403, detail="Insufficient permissions")

    user_id = current_user["user_id"]

    request = db_manager.get_deletion_request(request_id)
    if not request:
        raise HTTPException(status_code=404, detail="Deletion request not found")

    if request.status != "pending":
        raise HTTPException(status_code=400, detail="Request is not in pending status")

    # Reject the request
    error_msg = f"Rejected by {user_id}"
    if rejection_reason:
        error_msg += f": {rejection_reason}"

    success = db_manager.update_deletion_request_status(
        request_id,
        "rejected",
        error_message=error_msg
    )

    if not success:
        raise HTTPException(status_code=500, detail="Failed to reject deletion request")

    # Audit the rejection
    audit_manager.log_operation(
        operation="compliance.deletion.rejected",
        action="reject",
        resource_type="user_data",
        resource_id=request.user_id,
        metadata={
            "request_id": request_id,
            "rejected_by": user_id,
            "reason": rejection_reason
        }
    )

    return {"message": "Deletion request rejected"}
