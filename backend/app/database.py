from sqlalchemy import create_engine, Column, Integer, String, Text, DateTime, Boolean, JSON, Index, ForeignKey, Table
from sqlalchemy.ext.declarative import declarative_base
from sqlalchemy.orm import sessionmaker, Session, relationship
from sqlalchemy.pool import StaticPool
from typing import Optional, Dict, Any, List
from datetime import datetime
from .config import settings

# SQLAlchemy setup
engine = create_engine(
    settings.database_url,
    connect_args={
        "check_same_thread": False,  # Needed for SQLite
    } if settings.database_url.startswith("sqlite") else {},
    poolclass=StaticPool if settings.database_url.startswith("sqlite") else None,
    echo=settings.debug
)

SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

Base = declarative_base()

class RepositoryIndex(Base):
    """Model for storing repository indexing metadata."""
    __tablename__ = "repository_indexes"

    id = Column(Integer, primary_key=True, index=True)
    repo_id = Column(String(255), nullable=False, unique=True, index=True)
    repo_url = Column(String(500), nullable=True)
    provider = Column(String(50), nullable=True)  # github, gitlab
    owner = Column(String(255), nullable=True)
    name = Column(String(255), nullable=True)

    # Indexing status
    last_commit = Column(String(100), nullable=True)
    last_indexed_at = Column(DateTime, nullable=True)
    is_indexed = Column(Boolean, default=False)
    needs_reindex = Column(Boolean, default=False)

    # Statistics
    total_files = Column(Integer, default=0)
    total_chunks = Column(Integer, default=0)
    indexed_files = Column(Integer, default=0)
    indexed_chunks = Column(Integer, default=0)

    # Metadata
    languages = Column(JSON, nullable=True)  # List of detected languages with stats
    frameworks = Column(JSON, nullable=True)  # List of detected frameworks with confidence
    project_type = Column(String(100), nullable=True)  # backend, frontend, infra, etc.

    # Project Intelligence
    architecture_summary = Column(JSON, nullable=True)  # AI-generated architecture summary
    entry_points = Column(JSON, nullable=True)  # Identified entry points
    key_modules = Column(JSON, nullable=True)  # Key architectural modules
    dependencies = Column(JSON, nullable=True)  # Dependency mapping results
    dependency_graph = Column(JSON, nullable=True)  # Dependency graph structure

    # Timestamps
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    # Indexes
    __table_args__ = (
        Index('idx_repo_provider_owner', 'provider', 'owner'),
        Index('idx_repo_last_indexed', 'last_indexed_at'),
        Index('idx_repo_needs_reindex', 'needs_reindex'),
    )

class FileIndex(Base):
    """Model for storing file-level indexing metadata."""
    __tablename__ = "file_indexes"

    id = Column(Integer, primary_key=True, index=True)
    repo_id = Column(String(255), nullable=False, index=True)
    file_path = Column(String(500), nullable=False)

    # File metadata
    file_hash = Column(String(64), nullable=True)  # SHA256 hash of file content
    language = Column(String(50), nullable=True)
    size_bytes = Column(Integer, default=0)
    line_count = Column(Integer, default=0)

    # Chunking metadata
    chunk_count = Column(Integer, default=0)
    last_chunked_at = Column(DateTime, nullable=True)

    # Change tracking
    last_modified = Column(DateTime, nullable=True)
    change_detected_at = Column(DateTime, nullable=True)

    # Timestamps
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    # Indexes
    __table_args__ = (
        Index('idx_file_repo_path', 'repo_id', 'file_path', unique=True),
        Index('idx_file_hash', 'file_hash'),
        Index('idx_file_change_detected', 'change_detected_at'),
    )

class ChunkMetadata(Base):
    """Model for storing chunk-level metadata."""
    __tablename__ = "chunk_metadata"

    id = Column(Integer, primary_key=True, index=True)
    chunk_id = Column(String(100), nullable=False, unique=True, index=True)  # Qdrant ID
    repo_id = Column(String(255), nullable=False, index=True)
    file_path = Column(String(500), nullable=False)

    # Chunk details
    chunk_type = Column(String(50), nullable=True)  # semantic, text
    semantic_type = Column(String(50), nullable=True)  # function, class, etc.
    name = Column(String(255), nullable=True)  # function/class name
    start_line = Column(Integer, default=0)
    end_line = Column(Integer, default=0)

    # Content summary (for quick search/filtering)
    content_summary = Column(Text, nullable=True)  # First 200 chars or summary
    token_count = Column(Integer, default=0)

    # Quality metrics
    relevance_score = Column(Integer, default=0)  # 0-100, for ranking
    embedding_quality = Column(Integer, default=0)  # 0-100

    # Timestamps
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    # Indexes
    __table_args__ = (
        Index('idx_chunk_repo_file', 'repo_id', 'file_path'),
        Index('idx_chunk_type', 'chunk_type'),
        Index('idx_chunk_semantic_type', 'semantic_type'),
        Index('idx_chunk_relevance', 'relevance_score'),
    )

class IndexingJob(Base):
    """Model for tracking indexing jobs and their progress."""
    __tablename__ = "indexing_jobs"

    id = Column(Integer, primary_key=True, index=True)
    job_id = Column(String(100), nullable=False, unique=True, index=True)
    repo_id = Column(String(255), nullable=False, index=True)

    # Job details
    job_type = Column(String(50), nullable=False)  # full_index, incremental, webhook_sync, scheduled_sync
    trigger_type = Column(String(50), nullable=False)  # manual, webhook, scheduled, api

    # Status
    status = Column(String(50), nullable=False, default="pending")  # pending, running, completed, failed
    progress_percent = Column(Integer, default=0)

    # Statistics
    files_processed = Column(Integer, default=0)
    chunks_created = Column(Integer, default=0)
    chunks_updated = Column(Integer, default=0)
    chunks_deleted = Column(Integer, default=0)
    embeddings_generated = Column(Integer, default=0)

    # Timing
    started_at = Column(DateTime, nullable=True)
    completed_at = Column(DateTime, nullable=True)
    duration_seconds = Column(Integer, nullable=True)

    # Error handling
    error_message = Column(Text, nullable=True)
    retry_count = Column(Integer, default=0)

    # Metadata
    commit_hash = Column(String(100), nullable=True)
    webhook_payload = Column(JSON, nullable=True)

    # Timestamps
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    # Indexes
    __table_args__ = (
        Index('idx_job_repo_status', 'repo_id', 'status'),
        Index('idx_job_type_trigger', 'job_type', 'trigger_type'),
        Index('idx_job_created', 'created_at'),
    )

# Association tables for many-to-many relationships
user_teams = Table(
    'user_teams',
    Base.metadata,
    Column('user_id', String(255), ForeignKey('users.id'), primary_key=True),
    Column('team_id', Integer, ForeignKey('teams.id'), primary_key=True)
)

class User(Base):
    """Model for storing user information."""
    __tablename__ = "users"

    id = Column(String(255), primary_key=True, index=True)  # OAuth user ID
    email = Column(String(255), nullable=False, unique=True, index=True)
    username = Column(String(255), nullable=True, unique=True, index=True)
    name = Column(String(255), nullable=True)
    avatar_url = Column(String(500), nullable=True)
    provider = Column(String(50), nullable=False)  # github, gitlab, ldap, saml

    # Organization membership
    organization_id = Column(Integer, ForeignKey('organizations.id'), nullable=True)

    # Status
    is_active = Column(Boolean, default=True)
    is_superuser = Column(Boolean, default=False)

    # Metadata
    provider_data = Column(JSON, nullable=True)  # Additional data from OAuth provider
    preferences = Column(JSON, nullable=True)  # User preferences

    # Timestamps
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    last_login = Column(DateTime, nullable=True)

    # Relationships
    organization = relationship("Organization", back_populates="users")
    teams = relationship("Team", secondary=user_teams, back_populates="users")

class Organization(Base):
    """Model for storing organization information."""
    __tablename__ = "organizations"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(255), nullable=False, unique=True, index=True)
    display_name = Column(String(255), nullable=True)
    description = Column(Text, nullable=True)
    domain = Column(String(255), nullable=True)  # Primary domain for auto-assignment

    # Ownership
    created_by = Column(String(255), ForeignKey('users.id'), nullable=False)
    owner_id = Column(String(255), ForeignKey('users.id'), nullable=True)  # Current owner

    # Settings
    settings = Column(JSON, nullable=True)  # Organization settings
    is_active = Column(Boolean, default=True)

    # Limits and quotas
    max_users = Column(Integer, nullable=True)
    max_repos = Column(Integer, nullable=True)
    max_teams = Column(Integer, nullable=True)

    # Timestamps
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    # Relationships
    users = relationship("User", back_populates="organization", foreign_keys=[User.organization_id])
    teams = relationship("Team", back_populates="organization")
    creator = relationship("User", foreign_keys=[created_by])
    owner = relationship("User", foreign_keys=[owner_id])

class Team(Base):
    """Model for storing team information."""
    __tablename__ = "teams"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(255), nullable=False)
    display_name = Column(String(255), nullable=True)
    description = Column(Text, nullable=True)

    # Organization membership
    organization_id = Column(Integer, ForeignKey('organizations.id'), nullable=False)

    # Ownership
    created_by = Column(String(255), ForeignKey('users.id'), nullable=False)
    lead_id = Column(String(255), ForeignKey('users.id'), nullable=True)  # Team lead

    # Settings
    settings = Column(JSON, nullable=True)  # Team settings
    is_active = Column(Boolean, default=True)

    # Timestamps
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    # Relationships
    organization = relationship("Organization", back_populates="teams")
    users = relationship("User", secondary=user_teams, back_populates="teams")
    creator = relationship("User", foreign_keys=[created_by])
    lead = relationship("User", foreign_keys=[lead_id])

    # Indexes
    __table_args__ = (
        Index('idx_team_org_name', 'organization_id', 'name', unique=True),
    )

class DataRetentionPolicy(Base):
    """Model for storing data retention policies."""
    __tablename__ = "data_retention_policies"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(255), nullable=False, unique=True, index=True)
    display_name = Column(String(255), nullable=True)
    description = Column(Text, nullable=True)

    # Data type this policy applies to
    data_type = Column(String(100), nullable=False, index=True)  # audit_logs, embeddings, user_data, etc.

    # Retention settings
    retention_days = Column(Integer, nullable=True)  # Days to retain data, None = indefinite
    retention_months = Column(Integer, nullable=True)  # Alternative monthly retention
    retention_years = Column(Integer, nullable=True)  # Alternative yearly retention

    # Deletion behavior
    deletion_method = Column(String(50), nullable=False, default="hard_delete")  # hard_delete, soft_delete, anonymize
    auto_delete = Column(Boolean, default=True)  # Whether to automatically delete expired data

    # Scope
    organization_id = Column(Integer, ForeignKey('organizations.id'), nullable=True)  # Organization-specific, None = global
    is_system_policy = Column(Boolean, default=False)  # System default policies

    # Legal compliance
    legal_hold = Column(Boolean, default=False)  # Prevent deletion during legal holds
    compliance_frameworks = Column(JSON, nullable=True)  # List of compliance frameworks (GDPR, CCPA, etc.)

    # Status
    is_active = Column(Boolean, default=True)

    # Metadata
    created_by = Column(String(255), ForeignKey('users.id'), nullable=True)
    settings = Column(JSON, nullable=True)  # Additional policy settings

    # Timestamps
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    # Relationships
    organization = relationship("Organization")
    creator = relationship("User")

    # Indexes
    __table_args__ = (
        Index('idx_retention_data_type_org', 'data_type', 'organization_id'),
        Index('idx_retention_active', 'is_active'),
    )

class ComplianceSettings(Base):
    """Model for storing organization compliance settings."""
    __tablename__ = "compliance_settings"

    id = Column(Integer, primary_key=True, index=True)
    organization_id = Column(Integer, ForeignKey('organizations.id'), nullable=True)  # None = global settings

    # Compliance frameworks enabled
    gdpr_enabled = Column(Boolean, default=False)
    ccpa_enabled = Column(Boolean, default=False)
    hipaa_enabled = Column(Boolean, default=False)
    sox_enabled = Column(Boolean, default=False)
    custom_frameworks = Column(JSON, nullable=True)  # Custom compliance frameworks

    # Data processing settings
    data_processing_agreement = Column(Text, nullable=True)  # Legal agreement text
    privacy_policy_url = Column(String(500), nullable=True)
    terms_of_service_url = Column(String(500), nullable=True)

    # Data subject rights
    allow_data_export = Column(Boolean, default=True)
    allow_data_deletion = Column(Boolean, default=True)
    allow_data_portability = Column(Boolean, default=True)
    consent_required = Column(Boolean, default=False)

    # Data minimization
    anonymize_ip_addresses = Column(Boolean, default=False)
    anonymize_user_agents = Column(Boolean, default=False)
    limit_data_collection = Column(Boolean, default=False)

    # Audit and reporting
    audit_data_access = Column(Boolean, default=True)
    generate_compliance_reports = Column(Boolean, default=False)
    report_frequency = Column(String(50), nullable=True)  # daily, weekly, monthly

    # Incident response
    data_breach_notification_enabled = Column(Boolean, default=False)
    breach_notification_emails = Column(JSON, nullable=True)  # List of email addresses

    # Legal hold settings
    legal_hold_enabled = Column(Boolean, default=False)
    legal_hold_contact = Column(String(255), nullable=True)

    # Status
    is_active = Column(Boolean, default=True)

    # Metadata
    created_by = Column(String(255), ForeignKey('users.id'), nullable=True)
    settings = Column(JSON, nullable=True)  # Additional compliance settings

    # Timestamps
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    # Relationships
    organization = relationship("Organization")
    creator = relationship("User")

class DataDeletionRequest(Base):
    """Model for tracking data deletion requests (GDPR right to be forgotten)."""
    __tablename__ = "data_deletion_requests"

    id = Column(Integer, primary_key=True, index=True)
    request_id = Column(String(36), nullable=False, unique=True, index=True)  # UUID

    # Request details
    user_id = Column(String(255), ForeignKey('users.id'), nullable=False)
    organization_id = Column(Integer, ForeignKey('organizations.id'), nullable=True)
    request_type = Column(String(50), nullable=False)  # deletion, anonymization, export

    # Legal basis
    legal_basis = Column(String(100), nullable=True)  # gdpr, ccpa, voluntary, etc.
    justification = Column(Text, nullable=True)

    # Status
    status = Column(String(50), nullable=False, default="pending")  # pending, approved, rejected, completed, failed
    priority = Column(String(20), nullable=False, default="normal")  # low, normal, high, urgent

    # Processing details
    approved_by = Column(String(255), ForeignKey('users.id'), nullable=True)
    approved_at = Column(DateTime, nullable=True)
    completed_at = Column(DateTime, nullable=True)

    # Data scope
    data_types = Column(JSON, nullable=True)  # Types of data to delete/anonymize
    exclude_data_types = Column(JSON, nullable=True)  # Data types to preserve

    # Error handling
    error_message = Column(Text, nullable=True)
    retry_count = Column(Integer, default=0)

    # Audit trail
    audit_log_ids = Column(JSON, nullable=True)  # IDs of related audit log entries

    # Metadata
    settings = Column(JSON, nullable=True)  # Additional request settings

    # Timestamps
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    # Relationships
    user = relationship("User", foreign_keys=[user_id])
    organization = relationship("Organization")
    approver = relationship("User", foreign_keys=[approved_by])

    # Indexes
    __table_args__ = (
        Index('idx_deletion_user_status', 'user_id', 'status'),
        Index('idx_deletion_status_created', 'status', 'created_at'),
        Index('idx_deletion_type', 'request_type'),
    )

class DataExportRequest(Base):
    """Model for tracking data export requests (GDPR data portability)."""
    __tablename__ = "data_export_requests"

    id = Column(Integer, primary_key=True, index=True)
    request_id = Column(String(36), nullable=False, unique=True, index=True)  # UUID

    # Request details
    user_id = Column(String(255), ForeignKey('users.id'), nullable=False)
    organization_id = Column(Integer, ForeignKey('organizations.id'), nullable=True)
    format = Column(String(50), nullable=False, default="json")  # json, csv, xml, etc.

    # Data scope
    data_types = Column(JSON, nullable=True)  # Types of data to export
    date_range_start = Column(DateTime, nullable=True)
    date_range_end = Column(DateTime, nullable=True)

    # Status
    status = Column(String(50), nullable=False, default="pending")  # pending, processing, completed, failed
    priority = Column(String(20), nullable=False, default="normal")  # low, normal, high, urgent

    # Processing details
    file_path = Column(String(500), nullable=True)  # Path to exported file
    file_size = Column(Integer, nullable=True)  # Size in bytes
    download_url = Column(String(500), nullable=True)  # Temporary download URL
    expires_at = Column(DateTime, nullable=True)  # When download URL expires

    completed_at = Column(DateTime, nullable=True)

    # Error handling
    error_message = Column(Text, nullable=True)
    retry_count = Column(Integer, default=0)

    # Audit trail
    audit_log_ids = Column(JSON, nullable=True)  # IDs of related audit log entries

    # Metadata
    settings = Column(JSON, nullable=True)  # Additional request settings

    # Timestamps
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    # Relationships
    user = relationship("User", foreign_keys=[user_id])
    organization = relationship("Organization")

    # Indexes
    __table_args__ = (
        Index('idx_export_user_status', 'user_id', 'status'),
        Index('idx_export_status_created', 'status', 'created_at'),
        Index('idx_export_format', 'format'),
    )

def get_db() -> Session:
    """Get database session."""
    return SessionLocal()

def create_tables():
    """Create all database tables."""
    Base.metadata.create_all(bind=engine)

def drop_tables():
    """Drop all database tables."""
    Base.metadata.drop_all(bind=engine)

# Database operations
class DatabaseManager:
    """Manager for database operations."""

    def __init__(self):
        self.db = SessionLocal()

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        self.db.close()

    # Repository operations
    def get_repository_index(self, repo_id: str) -> Optional[RepositoryIndex]:
        """Get repository index metadata."""
        return self.db.query(RepositoryIndex).filter(RepositoryIndex.repo_id == repo_id).first()

    def create_or_update_repository_index(self, repo_id: str, **kwargs) -> RepositoryIndex:
        """Create or update repository index."""
        repo_index = self.get_repository_index(repo_id)
        if not repo_index:
            repo_index = RepositoryIndex(repo_id=repo_id, **kwargs)
            self.db.add(repo_index)
        else:
            for key, value in kwargs.items():
                setattr(repo_index, key, value)

        self.db.commit()
        self.db.refresh(repo_index)
        return repo_index

    def mark_repository_for_reindex(self, repo_id: str) -> bool:
        """Mark repository for reindexing."""
        repo_index = self.get_repository_index(repo_id)
        if repo_index:
            repo_index.needs_reindex = True
            repo_index.updated_at = datetime.utcnow()
            self.db.commit()
            return True
        return False

    def update_repository_stats(self, repo_id: str, stats: Dict[str, Any]) -> bool:
        """Update repository statistics."""
        repo_index = self.get_repository_index(repo_id)
        if repo_index:
            for key, value in stats.items():
                if hasattr(repo_index, key):
                    setattr(repo_index, key, value)
            repo_index.updated_at = datetime.utcnow()
            self.db.commit()
            return True
        return False

    # File operations
    def get_file_index(self, repo_id: str, file_path: str) -> Optional[FileIndex]:
        """Get file index metadata."""
        return self.db.query(FileIndex).filter(
            FileIndex.repo_id == repo_id,
            FileIndex.file_path == file_path
        ).first()

    def create_or_update_file_index(self, repo_id: str, file_path: str, **kwargs) -> FileIndex:
        """Create or update file index."""
        file_index = self.get_file_index(repo_id, file_path)
        if not file_index:
            file_index = FileIndex(repo_id=repo_id, file_path=file_path, **kwargs)
            self.db.add(file_index)
        else:
            for key, value in kwargs.items():
                setattr(file_index, key, value)

        self.db.commit()
        self.db.refresh(file_index)
        return file_index

    def delete_file_index(self, repo_id: str, file_path: str) -> bool:
        """Delete file index."""
        file_index = self.get_file_index(repo_id, file_path)
        if file_index:
            self.db.delete(file_index)
            self.db.commit()
            return True
        return False

    def get_files_needing_update(self, repo_id: str, since: datetime) -> List[FileIndex]:
        """Get files that need updating since a certain time."""
        return self.db.query(FileIndex).filter(
            FileIndex.repo_id == repo_id,
            FileIndex.change_detected_at >= since
        ).all()

    # Chunk operations
    def create_chunk_metadata(self, chunk_metadata: Dict[str, Any]) -> ChunkMetadata:
        """Create chunk metadata record."""
        chunk = ChunkMetadata(**chunk_metadata)
        self.db.add(chunk)
        self.db.commit()
        self.db.refresh(chunk)
        return chunk

    def update_chunk_metadata(self, chunk_id: str, **kwargs) -> bool:
        """Update chunk metadata."""
        chunk = self.db.query(ChunkMetadata).filter(ChunkMetadata.chunk_id == chunk_id).first()
        if chunk:
            for key, value in kwargs.items():
                setattr(chunk, key, value)
            chunk.updated_at = datetime.utcnow()
            self.db.commit()
            return True
        return False

    def delete_chunk_metadata(self, chunk_id: str) -> bool:
        """Delete chunk metadata."""
        chunk = self.db.query(ChunkMetadata).filter(ChunkMetadata.chunk_id == chunk_id).first()
        if chunk:
            self.db.delete(chunk)
            self.db.commit()
            return True
        return False

    def get_chunk_metadata(self, chunk_id: str) -> Optional[ChunkMetadata]:
        """Get chunk metadata."""
        return self.db.query(ChunkMetadata).filter(ChunkMetadata.chunk_id == chunk_id).first()

    def get_chunks_for_file(self, repo_id: str, file_path: str) -> List[ChunkMetadata]:
        """Get all chunks for a file."""
        return self.db.query(ChunkMetadata).filter(
            ChunkMetadata.repo_id == repo_id,
            ChunkMetadata.file_path == file_path
        ).all()

    # Job operations
    def create_indexing_job(self, job_data: Dict[str, Any]) -> IndexingJob:
        """Create indexing job record."""
        job = IndexingJob(**job_data)
        self.db.add(job)
        self.db.commit()
        self.db.refresh(job)
        return job

    def update_indexing_job(self, job_id: str, **kwargs) -> bool:
        """Update indexing job."""
        job = self.db.query(IndexingJob).filter(IndexingJob.job_id == job_id).first()
        if job:
            for key, value in kwargs.items():
                setattr(job, key, value)
            job.updated_at = datetime.utcnow()
            self.db.commit()
            return True
        return False

    def get_indexing_job(self, job_id: str) -> Optional[IndexingJob]:
        """Get indexing job."""
        return self.db.query(IndexingJob).filter(IndexingJob.job_id == job_id).first()

    def get_recent_jobs(self, repo_id: str, limit: int = 10) -> List[IndexingJob]:
        """Get recent indexing jobs for a repository."""
        return self.db.query(IndexingJob).filter(
            IndexingJob.repo_id == repo_id
        ).order_by(IndexingJob.created_at.desc()).limit(limit).all()

    # User operations
    def get_user(self, user_id: str) -> Optional[User]:
        """Get user by ID."""
        return self.db.query(User).filter(User.id == user_id).first()

    def get_user_by_email(self, email: str) -> Optional[User]:
        """Get user by email."""
        return self.db.query(User).filter(User.email == email).first()

    def create_or_update_user(self, user_data: Dict[str, Any]) -> User:
        """Create or update user."""
        user = self.get_user(user_data["id"])
        if not user:
            user = User(**user_data)
            self.db.add(user)
        else:
            for key, value in user_data.items():
                if hasattr(user, key):
                    setattr(user, key, value)
            user.updated_at = datetime.utcnow()

        self.db.commit()
        self.db.refresh(user)
        return user

    def update_user_last_login(self, user_id: str) -> bool:
        """Update user's last login timestamp."""
        user = self.get_user(user_id)
        if user:
            user.last_login = datetime.utcnow()
            self.db.commit()
            return True
        return False

    # Organization operations
    def get_organization(self, org_id: int) -> Optional[Organization]:
        """Get organization by ID."""
        return self.db.query(Organization).filter(Organization.id == org_id).first()

    def get_organization_by_name(self, name: str) -> Optional[Organization]:
        """Get organization by name."""
        return self.db.query(Organization).filter(Organization.name == name).first()

    def create_organization(self, org_data: Dict[str, Any]) -> Organization:
        """Create a new organization."""
        org = Organization(**org_data)
        self.db.add(org)
        self.db.commit()
        self.db.refresh(org)
        return org

    def update_organization(self, org_id: int, **kwargs) -> bool:
        """Update organization."""
        org = self.get_organization(org_id)
        if org:
            for key, value in kwargs.items():
                if hasattr(org, key):
                    setattr(org, key, value)
            org.updated_at = datetime.utcnow()
            self.db.commit()
            return True
        return False

    def delete_organization(self, org_id: int) -> bool:
        """Delete organization."""
        org = self.get_organization(org_id)
        if org:
            self.db.delete(org)
            self.db.commit()
            return True
        return False

    def get_user_organizations(self, user_id: str) -> List[Organization]:
        """Get organizations for a user."""
        return self.db.query(Organization).join(Organization.users).filter(User.id == user_id).all()

    def add_user_to_organization(self, user_id: str, org_id: int) -> bool:
        """Add user to organization."""
        user = self.get_user(user_id)
        org = self.get_organization(org_id)
        if user and org:
            user.organization_id = org_id
            self.db.commit()
            return True
        return False

    def remove_user_from_organization(self, user_id: str) -> bool:
        """Remove user from organization."""
        user = self.get_user(user_id)
        if user:
            user.organization_id = None
            self.db.commit()
            return True
        return False

    # Team operations
    def get_team(self, team_id: int) -> Optional[Team]:
        """Get team by ID."""
        return self.db.query(Team).filter(Team.id == team_id).first()

    def get_teams_by_organization(self, org_id: int) -> List[Team]:
        """Get teams for an organization."""
        return self.db.query(Team).filter(Team.organization_id == org_id).all()

    def create_team(self, team_data: Dict[str, Any]) -> Team:
        """Create a new team."""
        team = Team(**team_data)
        self.db.add(team)
        self.db.commit()
        self.db.refresh(team)
        return team

    def update_team(self, team_id: int, **kwargs) -> bool:
        """Update team."""
        team = self.get_team(team_id)
        if team:
            for key, value in kwargs.items():
                if hasattr(team, key):
                    setattr(team, key, value)
            team.updated_at = datetime.utcnow()
            self.db.commit()
            return True
        return False

    def delete_team(self, team_id: int) -> bool:
        """Delete team."""
        team = self.get_team(team_id)
        if team:
            self.db.delete(team)
            self.db.commit()
            return True
        return False

    def add_user_to_team(self, user_id: str, team_id: int) -> bool:
        """Add user to team."""
        user = self.get_user(user_id)
        team = self.get_team(team_id)
        if user and team and user.organization_id == team.organization_id:
            if team not in user.teams:
                user.teams.append(team)
                self.db.commit()
                return True
        return False

    def remove_user_from_team(self, user_id: str, team_id: int) -> bool:
        """Remove user from team."""
        user = self.get_user(user_id)
        team = self.get_team(team_id)
        if user and team and team in user.teams:
            user.teams.remove(team)
            self.db.commit()
            return True
        return False

    def get_team_users(self, team_id: int) -> List[User]:
        """Get users in a team."""
        team = self.get_team(team_id)
        if team:
            return team.users
        return []

    def get_user_teams(self, user_id: str) -> List[Team]:
        """Get teams for a user."""
        user = self.get_user(user_id)
        if user:
            return user.teams
        return []

    # Data retention policy operations
    def get_retention_policy(self, policy_id: int) -> Optional[DataRetentionPolicy]:
        """Get retention policy by ID."""
        return self.db.query(DataRetentionPolicy).filter(DataRetentionPolicy.id == policy_id).first()

    def get_retention_policy_by_name(self, name: str) -> Optional[DataRetentionPolicy]:
        """Get retention policy by name."""
        return self.db.query(DataRetentionPolicy).filter(DataRetentionPolicy.name == name).first()

    def get_retention_policies_by_data_type(self, data_type: str, org_id: Optional[int] = None) -> List[DataRetentionPolicy]:
        """Get retention policies for a data type."""
        query = self.db.query(DataRetentionPolicy).filter(
            DataRetentionPolicy.data_type == data_type,
            DataRetentionPolicy.is_active == True
        )

        if org_id:
            query = query.filter(
                (DataRetentionPolicy.organization_id == org_id) |
                (DataRetentionPolicy.organization_id.is_(None))  # Global policies
            )
        else:
            query = query.filter(DataRetentionPolicy.organization_id.is_(None))  # Only global policies

        return query.order_by(DataRetentionPolicy.organization_id.desc()).all()  # Org-specific first

    def create_retention_policy(self, policy_data: Dict[str, Any]) -> DataRetentionPolicy:
        """Create a new retention policy."""
        policy = DataRetentionPolicy(**policy_data)
        self.db.add(policy)
        self.db.commit()
        self.db.refresh(policy)
        return policy

    def update_retention_policy(self, policy_id: int, **kwargs) -> bool:
        """Update retention policy."""
        policy = self.get_retention_policy(policy_id)
        if policy:
            for key, value in kwargs.items():
                if hasattr(policy, key):
                    setattr(policy, key, value)
            policy.updated_at = datetime.utcnow()
            self.db.commit()
            return True
        return False

    def delete_retention_policy(self, policy_id: int) -> bool:
        """Delete retention policy."""
        policy = self.get_retention_policy(policy_id)
        if policy:
            self.db.delete(policy)
            self.db.commit()
            return True
        return False

    # Compliance settings operations
    def get_compliance_settings(self, org_id: Optional[int] = None) -> Optional[ComplianceSettings]:
        """Get compliance settings for organization or global."""
        return self.db.query(ComplianceSettings).filter(
            ComplianceSettings.organization_id == org_id,
            ComplianceSettings.is_active == True
        ).first()

    def create_or_update_compliance_settings(self, settings_data: Dict[str, Any]) -> ComplianceSettings:
        """Create or update compliance settings."""
        org_id = settings_data.get("organization_id")
        settings = self.get_compliance_settings(org_id)

        if not settings:
            settings = ComplianceSettings(**settings_data)
            self.db.add(settings)
        else:
            for key, value in settings_data.items():
                if hasattr(settings, key):
                    setattr(settings, key, value)
            settings.updated_at = datetime.utcnow()

        self.db.commit()
        self.db.refresh(settings)
        return settings

    # Data deletion request operations
    def create_deletion_request(self, request_data: Dict[str, Any]) -> DataDeletionRequest:
        """Create a data deletion request."""
        request = DataDeletionRequest(**request_data)
        self.db.add(request)
        self.db.commit()
        self.db.refresh(request)
        return request

    def get_deletion_request(self, request_id: str) -> Optional[DataDeletionRequest]:
        """Get deletion request by ID."""
        return self.db.query(DataDeletionRequest).filter(DataDeletionRequest.request_id == request_id).first()

    def get_pending_deletion_requests(self, org_id: Optional[int] = None, limit: int = 100) -> List[DataDeletionRequest]:
        """Get pending deletion requests."""
        query = self.db.query(DataDeletionRequest).filter(DataDeletionRequest.status == "pending")

        if org_id:
            query = query.filter(DataDeletionRequest.organization_id == org_id)

        return query.order_by(DataDeletionRequest.created_at).limit(limit).all()

    def update_deletion_request_status(self, request_id: str, status: str, **kwargs) -> bool:
        """Update deletion request status."""
        request = self.get_deletion_request(request_id)
        if request:
            request.status = status
            for key, value in kwargs.items():
                if hasattr(request, key):
                    setattr(request, key, value)
            request.updated_at = datetime.utcnow()
            self.db.commit()
            return True
        return False

    # Data export request operations
    def create_export_request(self, request_data: Dict[str, Any]) -> DataExportRequest:
        """Create a data export request."""
        request = DataExportRequest(**request_data)
        self.db.add(request)
        self.db.commit()
        self.db.refresh(request)
        return request

    def get_export_request(self, request_id: str) -> Optional[DataExportRequest]:
        """Get export request by ID."""
        return self.db.query(DataExportRequest).filter(DataExportRequest.request_id == request_id).first()

    def get_pending_export_requests(self, org_id: Optional[int] = None, limit: int = 100) -> List[DataExportRequest]:
        """Get pending export requests."""
        query = self.db.query(DataExportRequest).filter(DataExportRequest.status == "pending")

        if org_id:
            query = query.filter(DataExportRequest.organization_id == org_id)

        return query.order_by(DataExportRequest.created_at).limit(limit).all()

    def update_export_request_status(self, request_id: str, status: str, **kwargs) -> bool:
        """Update export request status."""
        request = self.get_export_request(request_id)
        if request:
            request.status = status
            for key, value in kwargs.items():
                if hasattr(request, key):
                    setattr(request, key, value)
            request.updated_at = datetime.utcnow()
            self.db.commit()
            return True
        return False

# Global database manager instance
db_manager = DatabaseManager()
