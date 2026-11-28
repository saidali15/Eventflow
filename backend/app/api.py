from datetime import UTC, datetime
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Header, Request, Response
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app import responses as views
from app.config import settings
from app.db import Session
from app.models import (
    ApiKey,
    Delivery,
    DeliveryOutbox,
    Endpoint,
    Environment,
    Member,
    Organization,
    Project,
    Subscription,
    User,
)
from app.schemas import (
    Accepted,
    AddMember,
    ChangeRole,
    EndpointInput,
    EndpointPatch,
    EventInput,
    KeyInput,
    Login,
    NamedInput,
    NamedPatch,
    ProjectInput,
    ProjectPatch,
    Register,
    SubscriptionInput,
    SubscriptionPatch,
)
from app.security import (
    COOKIE,
    Problem,
    check_origin,
    current_user,
    missing,
    new_key,
    password_hash,
    set_session,
    unauthorized,
    valid_password,
)
from app.services import audit, authorize, change_member, ingest, public

router = APIRouter()


async def session_dependency():
    async with Session() as session:
        yield session


DB = Annotated[AsyncSession, Depends(session_dependency)]


async def user_dependency(request: Request, db: DB):
    return await current_user(request, db)


Actor = Annotated[User, Depends(user_dependency)]


@router.post("/auth/register", status_code=201, response_model=views.UserView)
async def register(body: Register, request: Request, response: Response, db: DB):
    check_origin(request)
    user = User(
        email=body.email.casefold(),
        full_name=body.full_name,
        password_hash=await password_hash(body.password),
    )
    db.add(user)
    await db.commit()
    set_session(response, user)
    return public(user)


@router.post("/auth/login", response_model=views.UserView)
async def login(body: Login, request: Request, response: Response, db: DB):
    check_origin(request)
    user = await db.scalar(
        select(User).where(User.email == body.email.casefold(), User.is_active)
    )
    if user is None:
        await password_hash(body.password)
        raise unauthorized()
    if not await valid_password(body.password, user.password_hash):
        raise unauthorized()
    set_session(response, user)
    return public(user)


@router.post("/auth/logout", status_code=204)
async def logout(request: Request, response: Response):
    check_origin(request)
    response.delete_cookie(
        COOKIE,
        path="/api/v1",
        httponly=True,
        samesite="strict",
        secure=settings().app_env == "production",
    )


@router.get("/auth/me", response_model=views.UserView)
async def me(user: Actor):
    return public(user)


async def create(db, user, model, data, org_id=None):
    item = model(**data)
    db.add(item)
    await db.flush()
    if model is Organization:
        org_id = item.id
        db.add(Member(organization_id=org_id, user_id=user.id, role="OWNER"))
    audit(db, org_id, user.id, "resource.created", item)
    await db.commit()
    return public(item)


async def update(db, user, model, identifier, data, minimum="ADMIN"):
    item, org_id, _ = await authorize(db, user, model, identifier, minimum)
    for key, value in data.items():
        setattr(item, key, value)
    audit(db, org_id, user.id, "resource.updated", item, fields=sorted(data))
    await db.commit()
    await db.refresh(item)
    return public(item)


async def children(db, user, parent_model, parent_id, child_model, field):
    await authorize(db, user, parent_model, parent_id)
    return [
        public(row)
        for row in (
            await db.scalars(
                select(child_model)
                .where(field == parent_id)
                .order_by(child_model.created_at, child_model.id)
            )
        ).all()
    ]


async def single(db, user, model, identifier):
    item, _, _ = await authorize(db, user, model, identifier)
    return public(item)


@router.post("/organizations", status_code=201, response_model=views.OrganizationView)
async def create_org(body: NamedInput, db: DB, user: Actor):
    return {**await create(db, user, Organization, body.model_dump()), "role": "OWNER"}


@router.get("/organizations", response_model=list[views.OrganizationView])
async def organizations(db: DB, user: Actor):
    rows = await db.execute(
        select(Organization, Member.role)
        .join(Member)
        .where(Member.user_id == user.id)
        .order_by(Organization.created_at)
    )
    return [{**public(org), "role": role} for org, role in rows]


@router.get("/organizations/{identifier}", response_model=views.OrganizationView)
async def organization(identifier: UUID, db: DB, user: Actor):
    item, _, role = await authorize(db, user, Organization, identifier)
    return {**public(item), "role": role}


@router.patch("/organizations/{identifier}", response_model=views.OrganizationView)
async def edit_organization(identifier: UUID, body: NamedPatch, db: DB, user: Actor):
    return await update(
        db, user, Organization, identifier, body.model_dump(exclude_unset=True)
    )


@router.get(
    "/organizations/{identifier}/members", response_model=list[views.MemberView]
)
async def members(identifier: UUID, db: DB, user: Actor):
    await authorize(db, user, Organization, identifier)
    rows = await db.execute(
        select(Member, User.email, User.full_name)
        .join(User)
        .where(Member.organization_id == identifier)
        .order_by(Member.created_at)
    )
    return [
        {**public(member), "email": email, "full_name": name}
        for member, email, name in rows
    ]


@router.post(
    "/organizations/{identifier}/members",
    status_code=201,
    response_model=views.MemberView,
)
async def add_member(identifier: UUID, body: AddMember, db: DB, user: Actor):
    _, org_id, role = await authorize(
        db, user, Organization, identifier, "ADMIN", lock=True
    )
    if role != "OWNER" and body.role in {"ADMIN", "OWNER"}:
        raise Problem(403, "PERMISSION_DENIED", "Only an owner can grant that role.")
    target = await db.scalar(
        select(User).where(User.email == body.email.casefold(), User.is_active)
    )
    if target is None:
        raise missing()
    return await create(
        db,
        user,
        Member,
        dict(organization_id=org_id, user_id=target.id, role=body.role),
        org_id,
    )


@router.patch(
    "/organizations/{identifier}/members/{member_id}", response_model=views.MemberView
)
async def edit_member(
    identifier: UUID, member_id: UUID, body: ChangeRole, db: DB, user: Actor
):
    return await change_member(db, user, identifier, member_id, body.role)


@router.delete("/organizations/{identifier}/members/{member_id}", status_code=204)
async def remove_member(identifier: UUID, member_id: UUID, db: DB, user: Actor):
    await change_member(db, user, identifier, member_id, None)


@router.post(
    "/organizations/{identifier}/projects",
    status_code=201,
    response_model=views.ProjectView,
)
async def create_project(identifier: UUID, body: ProjectInput, db: DB, user: Actor):
    await authorize(db, user, Organization, identifier, "ADMIN")
    return await create(
        db,
        user,
        Project,
        {**body.model_dump(), "organization_id": identifier},
        identifier,
    )


@router.get(
    "/organizations/{identifier}/projects", response_model=list[views.ProjectView]
)
async def projects(identifier: UUID, db: DB, user: Actor):
    return await children(
        db, user, Organization, identifier, Project, Project.organization_id
    )


@router.get("/projects/{identifier}", response_model=views.ProjectView)
async def project(identifier: UUID, db: DB, user: Actor):
    return await single(db, user, Project, identifier)


@router.patch("/projects/{identifier}", response_model=views.ProjectView)
async def edit_project(identifier: UUID, body: ProjectPatch, db: DB, user: Actor):
    return await update(
        db, user, Project, identifier, body.model_dump(exclude_unset=True)
    )


@router.post(
    "/projects/{identifier}/environments",
    status_code=201,
    response_model=views.EnvironmentView,
)
async def create_environment(identifier: UUID, body: NamedInput, db: DB, user: Actor):
    _, org, _ = await authorize(db, user, Project, identifier, "ADMIN")
    return await create(
        db, user, Environment, {**body.model_dump(), "project_id": identifier}, org
    )


@router.get(
    "/projects/{identifier}/environments", response_model=list[views.EnvironmentView]
)
async def environments(identifier: UUID, db: DB, user: Actor):
    return await children(
        db, user, Project, identifier, Environment, Environment.project_id
    )


@router.get("/environments/{identifier}", response_model=views.EnvironmentView)
async def environment(identifier: UUID, db: DB, user: Actor):
    return await single(db, user, Environment, identifier)


@router.patch("/environments/{identifier}", response_model=views.EnvironmentView)
async def edit_environment(identifier: UUID, body: NamedPatch, db: DB, user: Actor):
    return await update(
        db, user, Environment, identifier, body.model_dump(exclude_unset=True)
    )


@router.post(
    "/environments/{identifier}/api-keys",
    status_code=201,
    response_model=views.IssuedKey,
)
async def create_key(
    identifier: UUID, body: KeyInput, db: DB, user: Actor, response: Response
):
    _, org, _ = await authorize(db, user, Environment, identifier, "ADMIN")
    if body.expires_at and body.expires_at <= datetime.now(UTC):
        raise Problem(422, "INVALID_EXPIRATION", "Expiration must be in the future.")
    prefix, hashed, secret = new_key()
    response.headers["Cache-Control"] = "no-store"
    return {
        **await create(
            db,
            user,
            ApiKey,
            {
                **body.model_dump(),
                "environment_id": identifier,
                "key_prefix": prefix,
                "key_hash": hashed,
            },
            org,
        ),
        "secret": secret,
    }


@router.get("/environments/{identifier}/api-keys", response_model=list[views.KeyView])
async def keys(identifier: UUID, db: DB, user: Actor):
    return await children(
        db, user, Environment, identifier, ApiKey, ApiKey.environment_id
    )


@router.delete("/api-keys/{identifier}", status_code=204)
async def revoke_key(identifier: UUID, db: DB, user: Actor):
    item, org, _ = await authorize(db, user, ApiKey, identifier, "ADMIN")
    await db.refresh(item, with_for_update=True)
    if item.status == "ACTIVE":
        item.status = "REVOKED"
        item.revoked_at = datetime.now(UTC)
        audit(db, org, user.id, "key.revoked", item)
    await db.commit()


@router.post(
    "/environments/{identifier}/endpoints",
    status_code=201,
    response_model=views.EndpointView,
)
async def create_endpoint(identifier: UUID, body: EndpointInput, db: DB, user: Actor):
    _, org, _ = await authorize(db, user, Environment, identifier, "MEMBER")
    return await create(
        db,
        user,
        Endpoint,
        {**body.model_dump(mode="json"), "environment_id": identifier},
        org,
    )


@router.get(
    "/environments/{identifier}/endpoints", response_model=list[views.EndpointView]
)
async def endpoints(identifier: UUID, db: DB, user: Actor):
    await authorize(db, user, Environment, identifier)
    counts = (
        select(Subscription.endpoint_id, func.count().label("total"))
        .group_by(Subscription.endpoint_id)
        .subquery()
    )
    rows = await db.execute(
        select(Endpoint, func.coalesce(counts.c.total, 0))
        .outerjoin(counts, counts.c.endpoint_id == Endpoint.id)
        .where(Endpoint.environment_id == identifier)
        .order_by(Endpoint.created_at, Endpoint.id)
    )
    return [{**public(item), "subscription_count": count} for item, count in rows]


@router.get("/endpoints/{identifier}", response_model=views.EndpointView)
async def endpoint(identifier: UUID, db: DB, user: Actor):
    return await single(db, user, Endpoint, identifier)


@router.patch("/endpoints/{identifier}", response_model=views.EndpointView)
async def edit_endpoint(identifier: UUID, body: EndpointPatch, db: DB, user: Actor):
    return await update(
        db,
        user,
        Endpoint,
        identifier,
        body.model_dump(mode="json", exclude_unset=True),
        "MEMBER",
    )


@router.post(
    "/endpoints/{identifier}/subscriptions",
    status_code=201,
    response_model=views.SubscriptionView,
)
async def create_subscription(
    identifier: UUID, body: SubscriptionInput, db: DB, user: Actor
):
    _, org, _ = await authorize(db, user, Endpoint, identifier, "MEMBER")
    return await create(
        db, user, Subscription, {**body.model_dump(), "endpoint_id": identifier}, org
    )


@router.get(
    "/endpoints/{identifier}/subscriptions", response_model=list[views.SubscriptionView]
)
async def subscriptions(identifier: UUID, db: DB, user: Actor):
    return await children(
        db, user, Endpoint, identifier, Subscription, Subscription.endpoint_id
    )


@router.get(
    "/environments/{identifier}/subscriptions",
    response_model=list[views.SubscriptionView],
)
async def environment_subscriptions(identifier: UUID, db: DB, user: Actor):
    await authorize(db, user, Environment, identifier)
    rows = await db.execute(
        select(Subscription, Endpoint.name, Endpoint.status)
        .join(Endpoint)
        .where(Endpoint.environment_id == identifier)
        .order_by(Subscription.event_type, Subscription.id)
    )
    return [
        {**public(item), "endpoint_name": name, "endpoint_status": status}
        for item, name, status in rows
    ]


@router.patch("/subscriptions/{identifier}", response_model=views.SubscriptionView)
async def edit_subscription(
    identifier: UUID, body: SubscriptionPatch, db: DB, user: Actor
):
    return await update(db, user, Subscription, identifier, body.model_dump(), "MEMBER")


@router.delete("/subscriptions/{identifier}", status_code=204)
async def delete_subscription(identifier: UUID, db: DB, user: Actor):
    item, org, _ = await authorize(db, user, Subscription, identifier, "MEMBER")
    await db.delete(item)
    audit(db, org, user.id, "resource.deleted", item)
    await db.commit()


@router.post("/events", status_code=202, response_model=Accepted)
async def publish_event(
    body: EventInput,
    db: DB,
    authorization: Annotated[str, Header()] = "",
    x_eventflow_environment: Annotated[UUID | None, Header()] = None,
):
    return await ingest(db, authorization, body, x_eventflow_environment)


@router.get("/endpoints/{identifier}/signing-secret")
async def endpoint_signing_secret(identifier: UUID, db: DB, user: Actor):
    from app.webhooks import signing_secret

    await authorize(db, user, Endpoint, identifier, "ADMIN")
    if settings().webhook_signing_key is None:
        raise Problem(409, "SIGNING_DISABLED", "Configure webhook signing first.")
    return {"secret": signing_secret(identifier)}


@router.post("/deliveries/{identifier}/replay", response_model=views.DeliveryView)
async def replay_delivery(identifier: UUID, db: DB, user: Actor):
    delivery, org_id, _ = await authorize(db, user, Delivery, identifier, "ADMIN")
    if settings().rabbitmq_url is None:
        raise Problem(
            409, "DISPATCH_DISABLED", "Configure RabbitMQ before replaying a delivery."
        )
    await db.refresh(delivery, with_for_update=True)
    if delivery.status != "FAILED":
        raise Problem(
            409, "DELIVERY_NOT_FAILED", "Only failed deliveries can be replayed."
        )
    sequence = delivery.attempt_count + 1
    job = await db.get(DeliveryOutbox, delivery.id, with_for_update=True)
    if job is None:
        job = DeliveryOutbox(delivery_id=delivery.id)
        db.add(job)
    job.sequence = sequence
    job.first_sequence = sequence
    job.available_at = datetime.now(UTC)
    job.published_at = None
    delivery.status = "PENDING"
    delivery.completed_at = None
    delivery.next_retry_at = None
    audit(db, org_id, user.id, "delivery.replayed", delivery)
    await db.commit()
    await db.refresh(delivery)
    return public(delivery)
