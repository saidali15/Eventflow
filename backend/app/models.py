from datetime import datetime
from uuid import UUID, uuid4

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    String,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class Base(DeclarativeBase):
    pass


class Record(Base):
    __abstract__ = True
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )


class Updated(Record):
    __abstract__ = True
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )


class Named(Updated):
    __abstract__ = True
    name: Mapped[str] = mapped_column(String(120))
    slug: Mapped[str] = mapped_column(String(80))
    status: Mapped[str] = mapped_column(String(16), default="ACTIVE")


class User(Updated):
    __tablename__ = "users"
    email: Mapped[str] = mapped_column(String(320), unique=True)
    full_name: Mapped[str] = mapped_column(String(120))
    password_hash: Mapped[str]
    is_active: Mapped[bool] = mapped_column(default=True)


class Organization(Named):
    __tablename__ = "organizations"
    __table_args__ = (
        UniqueConstraint("slug"),
        CheckConstraint("status IN ('ACTIVE','INACTIVE')"),
    )


class Member(Record):
    __tablename__ = "organization_members"
    __table_args__ = (
        UniqueConstraint("organization_id", "user_id"),
        CheckConstraint("role IN ('OWNER','ADMIN','MEMBER','VIEWER')"),
    )
    organization_id: Mapped[UUID] = mapped_column(ForeignKey("organizations.id"))
    user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id"), index=True)
    role: Mapped[str] = mapped_column(String(16))


class Project(Named):
    __tablename__ = "projects"
    __table_args__ = (
        UniqueConstraint("organization_id", "slug"),
        CheckConstraint("status IN ('ACTIVE','INACTIVE')"),
    )
    organization_id: Mapped[UUID] = mapped_column(ForeignKey("organizations.id"))
    description: Mapped[str] = mapped_column(default="")


class Environment(Named):
    __tablename__ = "environments"
    __table_args__ = (
        UniqueConstraint("project_id", "slug"),
        CheckConstraint("status IN ('ACTIVE','INACTIVE')"),
    )
    project_id: Mapped[UUID] = mapped_column(ForeignKey("projects.id"))


class ApiKey(Record):
    __tablename__ = "api_keys"
    __table_args__ = (CheckConstraint("status IN ('ACTIVE','REVOKED')"),)
    environment_id: Mapped[UUID] = mapped_column(
        ForeignKey("environments.id"), index=True
    )
    name: Mapped[str] = mapped_column(String(120))
    key_prefix: Mapped[str] = mapped_column(String(40), unique=True)
    key_hash: Mapped[str] = mapped_column(String(64))
    status: Mapped[str] = mapped_column(String(16), default="ACTIVE")
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class Endpoint(Updated):
    __tablename__ = "endpoints"
    __table_args__ = (
        UniqueConstraint("environment_id", "id"),
        CheckConstraint("timeout_seconds BETWEEN 1 AND 60"),
        CheckConstraint("status IN ('ACTIVE','INACTIVE')"),
    )
    environment_id: Mapped[UUID] = mapped_column(ForeignKey("environments.id"))
    name: Mapped[str] = mapped_column(String(120))
    url: Mapped[str] = mapped_column(String(2048))
    description: Mapped[str] = mapped_column(default="")
    status: Mapped[str] = mapped_column(String(16), default="ACTIVE")
    timeout_seconds: Mapped[int] = mapped_column(default=10)


class Subscription(Record):
    __tablename__ = "subscriptions"
    __table_args__ = (
        UniqueConstraint("endpoint_id", "event_type"),
        Index("ix_subscription_match", "event_type", "is_active"),
    )
    endpoint_id: Mapped[UUID] = mapped_column(ForeignKey("endpoints.id"))
    event_type: Mapped[str] = mapped_column(String(120))
    is_active: Mapped[bool] = mapped_column(default=True)


class Event(Record):
    __tablename__ = "events"
    __table_args__ = (
        UniqueConstraint("environment_id", "id"),
        Index("ix_events_timeline", "environment_id", "created_at", "id"),
    )
    environment_id: Mapped[UUID] = mapped_column(ForeignKey("environments.id"))
    event_type: Mapped[str] = mapped_column(String(120))
    source: Mapped[str] = mapped_column(String(120))
    external_event_id: Mapped[str | None] = mapped_column(String(200))
    payload: Mapped[dict] = mapped_column(JSONB)
    idempotency_key: Mapped[str | None] = mapped_column(String(200))
    request_fingerprint: Mapped[str | None] = mapped_column(String(64))


class Delivery(Updated):
    __tablename__ = "deliveries"
    __table_args__ = (
        ForeignKeyConstraint(
            ["environment_id", "event_id"], ["events.environment_id", "events.id"]
        ),
        ForeignKeyConstraint(
            ["environment_id", "endpoint_id"],
            ["endpoints.environment_id", "endpoints.id"],
        ),
        UniqueConstraint("event_id", "endpoint_id"),
        Index("ix_deliveries_timeline", "environment_id", "created_at", "id"),
        Index("ix_deliveries_endpoint", "endpoint_id"),
        CheckConstraint("attempt_count >= 0"),
        CheckConstraint(
            "status IN ('PENDING','QUEUED','PROCESSING','RETRY_SCHEDULED','DELIVERED','FAILED','CANCELLED')"
        ),
    )
    environment_id: Mapped[UUID] = mapped_column(ForeignKey("environments.id"))
    event_id: Mapped[UUID]
    endpoint_id: Mapped[UUID]
    target_url: Mapped[str] = mapped_column(String(2048))
    status: Mapped[str] = mapped_column(String(24), default="PENDING")
    attempt_count: Mapped[int] = mapped_column(default=0)
    last_attempt_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    next_retry_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class DeliveryOutbox(Base):
    __tablename__ = "delivery_outbox"
    __table_args__ = (
        CheckConstraint("sequence > 0", name="ck_delivery_outbox_sequence"),
        Index(
            "ix_delivery_outbox_pending",
            "available_at",
            "delivery_id",
            postgresql_where=text("published_at IS NULL"),
        ),
    )

    delivery_id: Mapped[UUID] = mapped_column(
        ForeignKey("deliveries.id"), primary_key=True
    )
    sequence: Mapped[int] = mapped_column(default=1)
    first_sequence: Mapped[int] = mapped_column(default=1)
    available_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class Attempt(Record):
    __tablename__ = "delivery_attempts"
    __table_args__ = (
        UniqueConstraint("delivery_id", "attempt_number"),
        CheckConstraint("attempt_number > 0"),
    )
    delivery_id: Mapped[UUID] = mapped_column(ForeignKey("deliveries.id"))
    attempt_number: Mapped[int]
    status: Mapped[str] = mapped_column(String(24))
    http_status_code: Mapped[int | None]
    duration_ms: Mapped[int | None]
    error_code: Mapped[str | None] = mapped_column(String(80))
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class Audit(Record):
    __tablename__ = "audit_logs"
    __table_args__ = (
        Index("ix_audit_timeline", "organization_id", "created_at", "id"),
    )
    organization_id: Mapped[UUID] = mapped_column(ForeignKey("organizations.id"))
    actor_id: Mapped[UUID | None] = mapped_column(ForeignKey("users.id"))
    action: Mapped[str] = mapped_column(String(80))
    resource_type: Mapped[str] = mapped_column(String(40))
    resource_id: Mapped[UUID]
    details: Mapped[dict] = mapped_column(JSONB, default=dict)
