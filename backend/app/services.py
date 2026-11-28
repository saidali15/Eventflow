import hmac
import json
from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy import func, select

from app.config import settings
from app.coordination import limit_publisher
from app.models import (
    ApiKey,
    Audit,
    Delivery,
    DeliveryOutbox,
    Endpoint,
    Environment,
    Event,
    Member,
    Organization,
    Project,
    Subscription,
    User,
)
from app.schemas import Accepted, EventInput
from app.security import Problem, key_digest, missing, unauthorized

ROLES = {"VIEWER": 0, "MEMBER": 1, "ADMIN": 2, "OWNER": 3}
PARENTS = {
    Project: (Organization, "organization_id"),
    Environment: (Project, "project_id"),
    ApiKey: (Environment, "environment_id"),
    Endpoint: (Environment, "environment_id"),
    Subscription: (Endpoint, "endpoint_id"),
    Event: (Environment, "environment_id"),
    Delivery: (Environment, "environment_id"),
}
PRIVATE_FIELDS = {"password_hash", "key_hash", "idempotency_key", "request_fingerprint"}


def public(record, *, omit=()):
    return {
        column.key: getattr(record, column.key)
        for column in record.__table__.columns
        if column.key not in PRIVATE_FIELDS and column.key not in omit
    }


async def resource(session, model, identifier: UUID):
    item = await session.get(model, identifier)
    if item is None:
        raise missing()
    return item


async def authorize(
    session, user: User, model, identifier, minimum="VIEWER", *, lock=False
):
    item = await resource(session, model, identifier)
    organization = item
    while type(organization) is not Organization:
        parent_model, field = PARENTS[type(organization)]
        organization = await resource(
            session, parent_model, getattr(organization, field)
        )
    if lock:
        await session.execute(
            select(Organization.id)
            .where(Organization.id == organization.id)
            .with_for_update()
        )
    member = await session.scalar(
        select(Member).where(
            Member.organization_id == organization.id,
            Member.user_id == user.id,
        )
    )
    if member is None:
        raise missing()
    if ROLES[member.role] < ROLES[minimum]:
        raise Problem(403, "PERMISSION_DENIED", "Your role cannot perform this action.")
    return item, organization.id, member.role


def audit(session, organization_id, actor_id, action, item, **details):
    session.add(
        Audit(
            organization_id=organization_id,
            actor_id=actor_id,
            action=action,
            resource_type=item.__tablename__,
            resource_id=item.id,
            details=details,
        )
    )


async def change_member(session, user, organization_id, member_id, role):
    _, _, actor_role = await authorize(
        session,
        user,
        Organization,
        organization_id,
        "ADMIN",
        lock=True,
    )
    member = await session.scalar(
        select(Member).where(
            Member.organization_id == organization_id,
            Member.id == member_id,
        )
    )
    if member is None:
        raise missing()
    if actor_role != "OWNER" and (
        member.role in {"OWNER", "ADMIN"} or role in {"OWNER", "ADMIN"}
    ):
        raise Problem(
            403, "PERMISSION_DENIED", "Only an owner can manage owners and admins."
        )
    if member.role == "OWNER" and role != "OWNER":
        owners = await session.scalar(
            select(func.count())
            .select_from(Member)
            .where(
                Member.organization_id == organization_id,
                Member.role == "OWNER",
            )
        )
        if owners <= 1:
            raise Problem(409, "FINAL_OWNER", "An organization must retain an owner.")
    if role is None:
        await session.delete(member)
    else:
        member.role = role
    audit(
        session,
        organization_id,
        user.id,
        "member.removed" if role is None else "member.role_changed",
        member,
        role=role,
    )
    result = public(member)
    await session.commit()
    return result


async def ingest(
    session,
    authorization: str,
    body: EventInput,
    expected_environment: UUID | None = None,
) -> Accepted:
    scheme, _, credential = authorization.partition(" ")
    prefix, separator, secret = credential.partition(".")
    if (
        scheme.lower() != "bearer"
        or not separator
        or len(prefix) != 23
        or not 32 <= len(secret) <= 80
    ):
        raise unauthorized()
    now = datetime.now(UTC)
    async with session.begin():
        result = (
            await session.execute(
                select(
                    ApiKey,
                    Organization.id,
                    Organization.status,
                    Project.status,
                    Environment.status,
                )
                .join(Environment, ApiKey.environment_id == Environment.id)
                .join(Project, Environment.project_id == Project.id)
                .join(Organization, Project.organization_id == Organization.id)
                .where(ApiKey.key_prefix == prefix)
                .with_for_update(of=ApiKey)
            )
        ).one_or_none()
        if result is None:
            raise unauthorized()
        key, org_id, *statuses = result
        if (
            not hmac.compare_digest(key.key_hash, key_digest(secret))
            or key.status != "ACTIVE"
            or (key.expires_at and key.expires_at <= now)
            or any(status != "ACTIVE" for status in statuses)
        ):
            raise unauthorized()
        if (
            expected_environment is not None
            and key.environment_id != expected_environment
        ):
            raise Problem(
                403,
                "ENVIRONMENT_MISMATCH",
                "The key belongs to a different environment.",
            )
        await limit_publisher(key.environment_id)
        try:
            encoded = json.dumps(
                body.payload, ensure_ascii=False, allow_nan=False, separators=(",", ":")
            ).encode()
            # PostgreSQL JSONB rejects escaped NUL characters.
            if "\\u0000" in encoded.decode():

                def reject_nul(value):
                    if isinstance(value, str) and "\x00" in value:
                        raise ValueError
                    if isinstance(value, list):
                        for entry in value:
                            reject_nul(entry)
                    if isinstance(value, dict):
                        for field, entry in value.items():
                            reject_nul(field)
                            reject_nul(entry)

                reject_nul(body.payload)
        except (ValueError, RecursionError):
            raise Problem(
                422, "INVALID_PAYLOAD", "Payload must be a valid JSON object."
            ) from None
        if len(encoded) > settings().max_payload_bytes:
            raise Problem(
                413, "PAYLOAD_TOO_LARGE", "Event payload exceeds the configured limit."
            )
        endpoints = (
            await session.scalars(
                select(Endpoint)
                .join(Subscription, Subscription.endpoint_id == Endpoint.id)
                .where(
                    Endpoint.environment_id == key.environment_id,
                    Endpoint.status == "ACTIVE",
                    Subscription.is_active,
                    Subscription.event_type == body.event_type,
                )
            )
        ).all()
        event = Event(environment_id=key.environment_id, **body.model_dump())
        session.add(event)
        await session.flush()
        deliveries = [
            Delivery(
                environment_id=key.environment_id,
                event_id=event.id,
                endpoint_id=endpoint.id,
                target_url=endpoint.url,
            )
            for endpoint in endpoints
        ]
        session.add_all(deliveries)
        await session.flush()
        session.add_all(
            DeliveryOutbox(delivery_id=delivery.id) for delivery in deliveries
        )
        key.last_used_at = now
        audit(
            session,
            org_id,
            None,
            "event.accepted",
            event,
            delivery_count=len(endpoints),
        )
        accepted = Accepted(
            event_id=str(event.id),
            matched_endpoints=len(endpoints),
            created_deliveries=len(endpoints),
            delivery_processing_enabled=settings().rabbitmq_url is not None,
        )
    return accepted
