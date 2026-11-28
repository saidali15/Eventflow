from datetime import datetime
from uuid import UUID

from pydantic import BaseModel


class RecordView(BaseModel):
    id: UUID
    created_at: datetime


class UpdatedView(RecordView):
    updated_at: datetime


class UserView(UpdatedView):
    email: str
    full_name: str
    is_active: bool


class NamedView(UpdatedView):
    name: str
    slug: str
    status: str


class OrganizationView(NamedView):
    role: str | None = None


class ProjectView(NamedView):
    organization_id: UUID
    description: str


class EnvironmentView(NamedView):
    project_id: UUID


class MemberView(RecordView):
    organization_id: UUID
    user_id: UUID
    role: str
    email: str | None = None
    full_name: str | None = None


class KeyView(RecordView):
    environment_id: UUID
    name: str
    key_prefix: str
    status: str
    expires_at: datetime | None
    revoked_at: datetime | None
    last_used_at: datetime | None


class IssuedKey(KeyView):
    secret: str


class EndpointView(UpdatedView):
    environment_id: UUID
    name: str
    url: str
    description: str
    status: str
    timeout_seconds: int
    subscription_count: int | None = None


class SubscriptionView(RecordView):
    endpoint_id: UUID
    event_type: str
    is_active: bool
    endpoint_name: str | None = None
    endpoint_status: str | None = None


class EventSummary(RecordView):
    environment_id: UUID
    event_type: str
    source: str
    external_event_id: str | None


class EventListItem(EventSummary):
    delivery_count: int
    delivery_statuses: dict[str, int]


class EventView(EventSummary):
    payload: dict


class DeliveryView(UpdatedView):
    environment_id: UUID
    event_id: UUID
    endpoint_id: UUID
    target_url: str
    status: str
    attempt_count: int
    last_attempt_at: datetime | None
    next_retry_at: datetime | None
    completed_at: datetime | None


class DeliveryListItem(DeliveryView):
    event_type: str
    endpoint_name: str


class AttemptView(RecordView):
    delivery_id: UUID
    attempt_number: int
    status: str
    http_status_code: int | None
    duration_ms: int | None
    error_code: str | None
    finished_at: datetime | None


class AuditView(RecordView):
    organization_id: UUID
    actor_id: UUID | None
    action: str
    resource_type: str
    resource_id: UUID
    details: dict
    actor_name: str | None = None


class PageView[T: RecordView](BaseModel):
    items: list[T]
    has_more: bool
    offset: int
    limit: int


class Count(BaseModel):
    name: str
    value: int


class RouteCount(BaseModel):
    source: str
    event_type: str
    endpoint: str
    endpoint_id: UUID
    status: str
    value: int


class AnalyticsView(BaseModel):
    start: datetime
    end: datetime
    interval: str
    total_events: int
    total_deliveries: int
    active_endpoints: int
    pending_deliveries: int
    failed_deliveries: int
    delivery_statuses: list[Count]
    event_types: list[Count]
    sources: list[Count]
    events: list[tuple[datetime, int]]
    deliveries: list[tuple[datetime, int]]
    heatmap: list[tuple[str, int, int]]
    routing: list[RouteCount]
    recent: list[EventSummary]
    recent_endpoints: list[EndpointView]
    recent_deliveries: list[DeliveryView]
    previous_events: int
    previous_deliveries: int


class InfrastructureView(BaseModel):
    capabilities: dict[str, bool]
    components: dict[str, str]
