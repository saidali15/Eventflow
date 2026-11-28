from asyncio import gather, timeout
from datetime import UTC, datetime, timedelta
from uuid import UUID

import aio_pika
from fastapi import APIRouter, Query
from pydantic import AwareDatetime
from sqlalchemy import String, cast, func, or_, select, text
from sqlalchemy.exc import SQLAlchemyError

from app import responses as views
from app.api import Actor, DB
from app.config import settings
from app.coordination import coordination_health
from app.dispatch import DEAD, QUEUE
from app.db import engine
from app.models import (
    Attempt,
    Audit,
    Delivery,
    Endpoint,
    Environment,
    Event,
    Organization,
    User,
)

from app.security import Problem
from app.services import authorize, public

router = APIRouter()


def date_filters(query, model, start, end):
    if start is not None:
        query = query.where(model.created_at >= start)
    if end is not None:
        query = query.where(model.created_at < end)
    return query


async def page(db, query, model, offset, limit, sort="desc"):
    query = query.order_by(
        model.created_at.asc() if sort == "asc" else model.created_at.desc(),
        model.id.asc() if sort == "asc" else model.id.desc(),
    )
    rows = (await db.execute(query.offset(offset).limit(limit + 1))).all()
    return {
        "items": [public(row[0], omit=("payload",)) for row in rows[:limit]],
        "has_more": len(rows) > limit,
        "offset": offset,
        "limit": limit,
    }


@router.get(
    "/environments/{identifier}/events",
    response_model=views.PageView[views.EventListItem],
)
async def events(
    identifier: UUID,
    db: DB,
    user: Actor,
    offset: int = Query(0, ge=0, le=100000),
    limit: int = Query(25, ge=1, le=100),
    event_type: str | None = None,
    source: str | None = None,
    search: str | None = Query(None, max_length=200),
    start: AwareDatetime | None = None,
    end: AwareDatetime | None = None,
    sort: str = Query("desc", pattern="^(asc|desc)$"),
):
    await authorize(db, user, Environment, identifier)
    query = select(Event).where(Event.environment_id == identifier)
    if event_type:
        query = query.where(Event.event_type == event_type)
    if source:
        query = query.where(Event.source == source)
    if search:
        query = query.where(
            or_(
                *(
                    column.icontains(search, autoescape=True)
                    for column in (
                        Event.event_type,
                        Event.source,
                        Event.external_event_id,
                        cast(Event.id, String),
                    )
                )
            )
        )
    result = await page(
        db, date_filters(query, Event, start, end), Event, offset, limit, sort
    )
    rows = await db.execute(
        select(Delivery.event_id, Delivery.status, func.count())
        .where(Delivery.event_id.in_([item["id"] for item in result["items"]]))
        .group_by(Delivery.event_id, Delivery.status)
    )
    statuses = {}
    for event_id, status, count in rows:
        statuses.setdefault(event_id, {})[status] = count
    for item in result["items"]:
        item["delivery_statuses"] = statuses.get(item["id"], {})
        item["delivery_count"] = sum(item["delivery_statuses"].values())
    return result


@router.get("/events/{identifier}", response_model=views.EventView)
async def event(identifier: UUID, db: DB, user: Actor):
    item, _, _ = await authorize(db, user, Event, identifier)
    return public(item)


async def delivery_page(db, query, offset, limit):
    result = await page(db, query, Delivery, offset, limit)
    event_ids = {item["event_id"] for item in result["items"]}
    endpoint_ids = {item["endpoint_id"] for item in result["items"]}
    event_types = dict(
        (
            await db.execute(
                select(Event.id, Event.event_type).where(Event.id.in_(event_ids))
            )
        ).all()
    )
    names = dict(
        (
            await db.execute(
                select(Endpoint.id, Endpoint.name).where(Endpoint.id.in_(endpoint_ids))
            )
        ).all()
    )
    for item in result["items"]:
        item["event_type"] = event_types[item["event_id"]]
        item["endpoint_name"] = names[item["endpoint_id"]]
    return result


@router.get(
    "/events/{identifier}/deliveries",
    response_model=views.PageView[views.DeliveryListItem],
)
async def event_deliveries(
    identifier: UUID,
    db: DB,
    user: Actor,
    offset: int = Query(0, ge=0, le=100000),
    limit: int = Query(25, ge=1, le=100),
):
    await authorize(db, user, Event, identifier)
    return await delivery_page(
        db, select(Delivery).where(Delivery.event_id == identifier), offset, limit
    )


@router.get(
    "/environments/{identifier}/deliveries",
    response_model=views.PageView[views.DeliveryListItem],
)
async def deliveries(
    identifier: UUID,
    db: DB,
    user: Actor,
    offset: int = Query(0, ge=0, le=100000),
    limit: int = Query(25, ge=1, le=100),
    status: str | None = None,
    endpoint_id: UUID | None = None,
    event_type: str | None = None,
    start: AwareDatetime | None = None,
    end: AwareDatetime | None = None,
):
    await authorize(db, user, Environment, identifier)
    query = select(Delivery).where(Delivery.environment_id == identifier)
    if status:
        query = query.where(Delivery.status == status)
    if endpoint_id:
        query = query.where(Delivery.endpoint_id == endpoint_id)
    if event_type:
        query = query.where(
            Delivery.event_id.in_(
                select(Event.id).where(
                    Event.environment_id == identifier, Event.event_type == event_type
                )
            )
        )
    return await delivery_page(
        db, date_filters(query, Delivery, start, end), offset, limit
    )


@router.get("/deliveries/{identifier}", response_model=views.DeliveryView)
async def delivery(identifier: UUID, db: DB, user: Actor):
    item, _, _ = await authorize(db, user, Delivery, identifier)
    return public(item)


@router.get(
    "/deliveries/{identifier}/attempts",
    response_model=views.PageView[views.AttemptView],
)
async def attempts(
    identifier: UUID,
    db: DB,
    user: Actor,
    offset: int = Query(0, ge=0, le=100000),
    limit: int = Query(25, ge=1, le=100),
):
    await authorize(db, user, Delivery, identifier)
    return await page(
        db,
        select(Attempt).where(Attempt.delivery_id == identifier),
        Attempt,
        offset,
        limit,
    )


@router.get(
    "/organizations/{identifier}/audit", response_model=views.PageView[views.AuditView]
)
async def audit_log(
    identifier: UUID,
    db: DB,
    user: Actor,
    offset: int = Query(0, ge=0, le=100000),
    limit: int = Query(25, ge=1, le=100),
    action: str | None = None,
    resource_type: str | None = None,
):
    await authorize(db, user, Organization, identifier, "ADMIN")
    query = select(Audit).where(Audit.organization_id == identifier)
    if action:
        query = query.where(Audit.action == action)
    if resource_type:
        query = query.where(Audit.resource_type == resource_type)
    result = await page(db, query, Audit, offset, limit)
    actors = dict(
        (
            await db.execute(
                select(User.id, User.full_name).where(
                    User.id.in_(
                        {
                            item["actor_id"]
                            for item in result["items"]
                            if item["actor_id"]
                        }
                    )
                )
            )
        ).all()
    )
    for item in result["items"]:
        item["actor_name"] = actors.get(item["actor_id"], "API publisher")
    return result


@router.get("/environments/{identifier}/analytics", response_model=views.AnalyticsView)
async def analytics(
    identifier: UUID,
    db: DB,
    user: Actor,
    start: AwareDatetime | None = None,
    end: AwareDatetime | None = None,
):
    await authorize(db, user, Environment, identifier)
    end = end or datetime.now(UTC)
    start = start or end - timedelta(days=1)
    elapsed = end - start
    if elapsed <= timedelta(0) or elapsed > timedelta(days=30):
        raise Problem(422, "INVALID_WINDOW", "Choose a range of up to 30 days.")
    stride = (
        "1 minute"
        if elapsed <= timedelta(hours=1)
        else (
            "15 minutes"
            if elapsed <= timedelta(hours=6)
            else "1 hour"
            if elapsed <= timedelta(days=7)
            else "1 day"
        )
    )

    def scoped(query, model):
        return date_filters(
            query.where(model.environment_id == identifier), model, start, end
        )

    async def distribution(model, field, limit=None):
        count = func.count()
        query = (
            scoped(select(field, count), model)
            .group_by(field)
            .order_by(count.desc(), field)
        )
        if limit:
            query = query.limit(limit)
        return [
            {"name": name, "value": value} for name, value in await db.execute(query)
        ]

    async def series(model):
        # Stride only uses the literals selected above.
        bucket = func.date_bin(text(f"INTERVAL '{stride}'"), model.created_at, start)
        rows = await db.execute(
            scoped(select(bucket, func.count()), model)
            .group_by(bucket)
            .order_by(bucket)
        )
        return [[stamp, count] for stamp, count in rows]

    totals = (await db.execute(scoped(select(func.count()), Event))).scalar_one()
    statuses = await distribution(Delivery, Delivery.status)

    async def previous(model):
        return await db.scalar(
            date_filters(
                select(func.count())
                .select_from(model)
                .where(model.environment_id == identifier),
                model,
                start - elapsed,
                start,
            )
        )

    async def recent_records(model):
        return (
            await db.scalars(
                scoped(select(model), model)
                .order_by(model.created_at.desc(), model.id.desc())
                .limit(4)
            )
        ).all()

    active = await db.scalar(
        select(func.count())
        .select_from(Endpoint)
        .where(Endpoint.environment_id == identifier, Endpoint.status == "ACTIVE")
    )
    clock = func.timezone("UTC", Event.created_at)
    hour = func.extract("hour", clock)
    day = func.date_trunc("day", clock)
    heatmap = await db.execute(
        scoped(select(day, hour, func.count()), Event).group_by(day, hour)
    )
    route_rows = await db.execute(
        scoped(
            select(
                Event.source,
                Event.event_type,
                Endpoint.name,
                Endpoint.id,
                Delivery.status,
                func.count(),
            )
            .select_from(Delivery)
            .join(Event, Delivery.event_id == Event.id)
            .join(Endpoint, Delivery.endpoint_id == Endpoint.id),
            Delivery,
        )
        .group_by(
            Event.source, Event.event_type, Endpoint.name, Endpoint.id, Delivery.status
        )
        .order_by(
            func.count().desc(),
            Event.source,
            Event.event_type,
            Endpoint.id,
            Delivery.status,
        )
        .limit(60)
    )
    recent = (
        await db.scalars(
            scoped(select(Event), Event)
            .order_by(Event.created_at.desc(), Event.id.desc())
            .limit(6)
        )
    ).all()
    return {
        "start": start,
        "end": end,
        "interval": stride,
        "total_events": totals,
        "previous_events": await previous(Event),
        "previous_deliveries": await previous(Delivery),
        "total_deliveries": sum(item["value"] for item in statuses),
        "active_endpoints": active,
        "pending_deliveries": next(
            (item["value"] for item in statuses if item["name"] == "PENDING"), 0
        ),
        "failed_deliveries": next(
            (item["value"] for item in statuses if item["name"] == "FAILED"), 0
        ),
        "delivery_statuses": statuses,
        "event_types": await distribution(Event, Event.event_type, 20),
        "sources": await distribution(Event, Event.source, 20),
        "events": await series(Event),
        "deliveries": await series(Delivery),
        "heatmap": [[stamp.date().isoformat(), int(h), n] for stamp, h, n in heatmap],
        "routing": [
            {
                "source": source,
                "event_type": event_type,
                "endpoint": name,
                "endpoint_id": endpoint_id,
                "status": status,
                "value": count,
            }
            for source, event_type, name, endpoint_id, status, count in route_rows
        ],
        "recent": [public(item, omit=("payload",)) for item in recent],
        "recent_endpoints": [public(item) for item in await recent_records(Endpoint)],
        "recent_deliveries": [public(item) for item in await recent_records(Delivery)],
    }


async def database_ready():
    try:
        async with timeout(3), engine.connect() as connection:
            await connection.execute(text("SELECT 1"))
    except (SQLAlchemyError, OSError, TimeoutError):
        return False
    return True


async def broker_health():
    url = settings().rabbitmq_url
    if url is None:
        return {}
    state = {
        "RabbitMQ": "Unavailable",
        "RabbitMQ queues": "Unknown",
        "Dead-letter queues": "Unknown",
    }
    try:
        async with timeout(2):
            connection = await aio_pika.connect(url.get_secret_value(), timeout=1.5)
            async with connection:
                state["RabbitMQ"] = "Operational"
                for queue, label in (
                    (QUEUE, "RabbitMQ queues"),
                    (DEAD, "Dead-letter queues"),
                ):
                    async with await connection.channel() as channel:
                        try:
                            await channel.declare_queue(queue, passive=True)
                            state[label] = "Operational"
                        except aio_pika.exceptions.ChannelNotFoundEntity:
                            state[label] = "Unavailable"
    except (OSError, TimeoutError, aio_pika.exceptions.AMQPException):
        pass
    return state


@router.get("/infrastructure", response_model=views.InfrastructureView)
async def infrastructure(user: Actor):
    ready, broker, coordination = await gather(
        database_ready(), broker_health(), coordination_health()
    )
    redis, processes = coordination
    config = settings()
    dispatch_configured = config.rabbitmq_url is not None
    configured = "Configured" if dispatch_configured else "Not configured"
    if broker.get("RabbitMQ") != "Operational":
        processes = {}
    return {
        "capabilities": {
            "event_ingestion": True,
            "endpoint_management": True,
            "transactional_outbox": True,
            "delivery_processing": dispatch_configured,
            "rabbitmq": dispatch_configured,
            "delivery_retries": dispatch_configured,
            "manual_replay": dispatch_configured,
            "redis": config.redis_url is not None,
            "distributed_rate_limiting": config.redis_url is not None,
            "distributed_tracing": False,
        },
        "components": {
            "FastAPI": "Operational",
            "PostgreSQL": "Operational" if ready else "Unavailable",
            "API gateway": "Configured"
            if config.gateway_configured
            else "Not configured",
            "Redis": redis,
            "Transactional outbox": "Configured",
            "Retry scheduler": configured,
            "Customer endpoints": "Unknown"
            if dispatch_configured
            else "Not configured",
            **dict.fromkeys(
                (
                    "Outbox relay",
                    "RabbitMQ",
                    "RabbitMQ queues",
                    "Delivery workers",
                    "Dead-letter queues",
                ),
                configured,
            ),
            **broker,
            **processes,
        },
    }
