import asyncio
import os
from datetime import UTC, datetime, timedelta
from uuid import uuid4

import jwt
import pytest
from httpx import ASGITransport, AsyncClient

pytestmark = pytest.mark.skipif(
    os.getenv("EVENTFLOW_INTEGRATION") != "1",
    reason="Requires isolated migrated PostgreSQL",
)
ORIGIN = {"Origin": "http://localhost:5173"}


@pytest.fixture
async def app():
    from app.config import settings
    from sqlalchemy.engine import make_url

    config = settings()
    assert config.app_env == "test" and make_url(config.database_url).database.endswith(
        "_test"
    )
    from app.db import engine
    from app.main import app

    yield app
    await engine.dispose()


def browser(app):
    return AsyncClient(
        transport=ASGITransport(app=app), base_url="http://test", headers=ORIGIN
    )


async def call(client, method, path, status, body=None, **kwargs):
    response = await client.request(method, "/api/v1" + path, json=body, **kwargs)
    assert response.status_code == status, response.text
    if status >= 400:
        assert (
            response.json()["error"]["request_id"] == response.headers["x-request-id"]
        )
    return response.json() if response.content else None


async def register(client):
    credentials = {
        "email": f"{uuid4().hex}@example.com",
        "password": "long-local-test-password",
    }
    result = await call(
        client,
        "POST",
        "/auth/register",
        201,
        {**credentials, "full_name": "Test Account"},
    )
    assert "password_hash" not in result
    return credentials


async def hierarchy(client):
    org = await call(
        client, "POST", "/organizations", 201, {"name": "Test Org", "slug": uuid4().hex}
    )
    org_path = "/organizations/" + org["id"]
    project = await call(
        client,
        "POST",
        org_path + "/projects",
        201,
        {"name": "Project", "slug": "project"},
    )
    project_path = "/projects/" + project["id"]
    env = await call(
        client,
        "POST",
        project_path + "/environments",
        201,
        {"name": "Development", "slug": "development"},
    )
    return org_path, project_path, "/environments/" + env["id"]


def credential(key):
    return {"Authorization": "Bearer " + key["secret"]}


@pytest.mark.asyncio
async def test_authentication_and_role_permissions(app):
    async with browser(app) as owner, browser(app) as viewer:
        await call(owner, "GET", "/auth/me", 401)
        creds = await register(owner)
        assert (await call(owner, "GET", "/auth/me", 200))["email"] == creds["email"]
        await call(
            owner, "POST", "/auth/register", 409, {**creds, "full_name": "Duplicate"}
        )
        await call(owner, "POST", "/auth/logout", 204)
        await call(owner, "GET", "/auth/me", 401)
        await call(
            owner, "POST", "/auth/login", 401, {**creds, "password": "incorrect"}
        )
        actor = await call(owner, "POST", "/auth/login", 200, creds)
        from app.config import settings

        expired = jwt.encode(
            {
                "sub": actor["id"],
                "iss": "eventflow",
                "aud": "eventflow-management",
                "exp": datetime.now(UTC) - timedelta(seconds=1),
            },
            settings().jwt_secret.get_secret_value(),
            algorithm="HS256",
        )
        async with browser(app) as expired_session:
            expired_session.cookies.set("eventflow_session", expired)
            await call(expired_session, "GET", "/auth/me", 401)
        assert (
            await owner.post(
                "/api/v1/organizations",
                headers={"Origin": "https://other.example"},
                json={"name": "Denied", "slug": "denied"},
            )
        ).status_code == 403
        other = await register(viewer)
        org, _, env = await hierarchy(owner)
        await call(viewer, "GET", env, 404)
        member = await call(
            owner,
            "POST",
            org + "/members",
            201,
            {"email": other["email"], "role": "VIEWER"},
        )
        await call(viewer, "GET", env, 200)
        await call(viewer, "GET", env + "/analytics", 200)
        await call(viewer, "POST", env + "/api-keys", 403, {"name": "Forbidden"})
        await call(viewer, "GET", org + "/audit", 403)
        await call(
            owner, "PATCH", org + "/members/" + member["id"], 200, {"role": "MEMBER"}
        )
        await call(
            viewer,
            "POST",
            env + "/endpoints",
            201,
            {"name": "Allowed", "url": "https://example.com"},
        )
        await call(owner, "DELETE", org + "/members/" + member["id"], 204)
        await call(viewer, "GET", env, 404)


@pytest.mark.asyncio
async def test_final_owner_concurrent_requests(app):
    async with browser(app) as first, browser(app) as second:
        await register(first)
        other = await register(second)
        org, _, _ = await hierarchy(first)
        await call(
            first,
            "POST",
            org + "/members",
            201,
            {"email": other["email"], "role": "OWNER"},
        )
        members = await call(first, "GET", org + "/members", 200)
        mine = next(row for row in members if row["email"] != other["email"])
        theirs = next(row for row in members if row["email"] == other["email"])
        results = await asyncio.gather(
            first.patch(
                "/api/v1" + org + "/members/" + mine["id"], json={"role": "ADMIN"}
            ),
            second.patch(
                "/api/v1" + org + "/members/" + theirs["id"], json={"role": "ADMIN"}
            ),
        )
        assert sorted(response.status_code for response in results) == [200, 409]


@pytest.mark.asyncio
async def test_publish_acceptance_and_tenant_isolation(app):
    async with browser(app) as client, browser(app) as outsider:
        await register(client)
        await register(outsider)
        org, project, env = await hierarchy(client)
        other = await call(
            client,
            "POST",
            project + "/environments",
            201,
            {"name": "Production", "slug": "production"},
        )
        key = await call(client, "POST", env + "/api-keys", 201, {"name": "Publisher"})
        key_list = await call(client, "GET", env + "/api-keys", 200)
        assert "secret" not in key_list[0] and "key_hash" not in key_list[0]
        for i in range(6):
            target = "/environments/" + other["id"] if i == 5 else env
            endpoint = await call(
                client,
                "POST",
                target + "/endpoints",
                201,
                {
                    "name": f"Endpoint {i}",
                    "url": f"https://example.invalid/hook/{i}",
                },
            )
            path = "/endpoints/" + endpoint["id"]
            await call(
                client,
                "POST",
                path + "/subscriptions",
                201,
                {"event_type": "order.created", "is_active": i != 4},
            )
            if i == 0:
                await call(
                    client,
                    "POST",
                    path + "/subscriptions",
                    409,
                    {"event_type": "order.created"},
                )
            if i == 3:
                await call(client, "PATCH", path, 200, {"status": "INACTIVE"})
        event = {
            "event_type": "order.created",
            "source": "order-service",
            "payload": {"amount": 5000},
        }
        result = await call(
            client, "POST", "/events", 202, event, headers=credential(key)
        )
        assert result["created_deliveries"] == result["matched_endpoints"] == 3
        assert not result["delivery_processing_enabled"]
        await call(
            client,
            "POST",
            "/events",
            403,
            event,
            headers={**credential(key), "X-EventFlow-Environment": other["id"]},
        )
        event_path = "/events/" + result["event_id"]
        assert (await call(client, "GET", event_path, 200))["payload"] == {
            "amount": 5000
        }
        pending = (await call(client, "GET", event_path + "/deliveries", 200))["items"]
        assert len(pending) == 3 and len({row["endpoint_id"] for row in pending}) == 3
        for delivery in pending:
            assert delivery["status"] == "PENDING" and delivery["attempt_count"] == 0
            path = "/deliveries/" + delivery["id"]
            assert not (await call(client, "GET", path + "/attempts", 200))["items"]
            await call(outsider, "GET", path, 404)
        await call(outsider, "GET", event_path, 404)
        await call(outsider, "GET", env + "/analytics", 404)
        analytics = await call(client, "GET", env + "/analytics", 200)
        assert (analytics["total_events"], analytics["pending_deliveries"]) == (1, 3)
        assert len(analytics["routing"]) == 3 and len(analytics["events"]) == 1
        assert not (
            await call(client, "GET", "/environments/" + other["id"] + "/events", 200)
        )["items"]
        empty = await call(
            client,
            "POST",
            "/events",
            202,
            {**event, "event_type": "different.event"},
            headers=credential(key),
        )
        assert empty["created_deliveries"] == 0
        listing = await call(client, "GET", env + "/events?limit=1", 200)
        assert listing["has_more"] and len(listing["items"]) == 1
        assert not (await call(client, "GET", env + "/events?source=missing", 200))[
            "items"
        ]
        assert (
            await call(client, "GET", env + "/events?event_type=order.created", 200)
        )["items"][0]["delivery_count"] == 3
        assert (await call(client, "GET", org + "/audit?action=event.accepted", 200))[
            "items"
        ]
        health = await call(client, "GET", "/infrastructure", 200)
        assert health["components"]["PostgreSQL"] == "Operational"
        assert health["components"]["RabbitMQ"] == "Not configured"
        assert (await client.get("/health/live")).status_code == 200
        assert (await client.get("/health/ready")).status_code == 200
        await call(client, "DELETE", "/api-keys/" + key["id"], 204)
        await call(client, "POST", "/events", 401, event, headers=credential(key))


@pytest.mark.asyncio
async def test_payload_limits_and_expiration(app):
    from app.config import settings

    async with browser(app) as client:
        await register(client)
        _, _, env = await hierarchy(client)
        key = await call(client, "POST", env + "/api-keys", 201, {"name": "Publisher"})
        event = {"event_type": "order.created", "source": "orders", "payload": {}}
        await call(
            client,
            "POST",
            "/events",
            422,
            {**event, "payload": []},
            headers=credential(key),
        )
        await call(
            client,
            "POST",
            "/events",
            413,
            {**event, "payload": {"value": "a" * settings().max_payload_bytes}},
            headers=credential(key),
        )
        await call(
            client,
            "POST",
            "/events",
            413,
            {**event, "payload": {"value": "a" * settings().max_request_bytes}},
            headers=credential(key),
        )
        await call(
            client,
            "POST",
            env + "/api-keys",
            422,
            {"name": "Expired", "expires_at": datetime.now(UTC).isoformat()},
        )
        fresh = await call(
            client,
            "POST",
            env + "/api-keys",
            201,
            {
                "name": "Expiring",
                "expires_at": (datetime.now(UTC) + timedelta(hours=1)).isoformat(),
            },
        )
        from app.db import Session
        from app.models import ApiKey
        from uuid import UUID

        async with Session.begin() as db:
            record = await db.get(ApiKey, UUID(fresh["id"]))
            record.expires_at = datetime.now(UTC) - timedelta(seconds=1)
        await call(client, "POST", "/events", 401, event, headers=credential(fresh))


@pytest.mark.asyncio
async def test_delivery_insert_failure_rolls_back_event(app):
    from sqlalchemy import event
    from app.db import engine

    async with browser(app) as client:
        await register(client)
        _, _, env = await hierarchy(client)
        key = await call(client, "POST", env + "/api-keys", 201, {"name": "Publisher"})
        endpoint = await call(
            client,
            "POST",
            env + "/endpoints",
            201,
            {"name": "Endpoint", "url": "https://example.invalid"},
        )
        await call(
            client,
            "POST",
            "/endpoints/" + endpoint["id"] + "/subscriptions",
            201,
            {"event_type": "order.created"},
        )

        def fail_delivery(conn, cursor, statement, parameters, context, executemany):
            if statement.startswith("INSERT INTO deliveries"):
                raise RuntimeError("Forced test failure")

        event.listen(engine.sync_engine, "before_cursor_execute", fail_delivery)
        try:
            await call(
                client,
                "POST",
                "/events",
                500,
                {"event_type": "order.created", "source": "orders", "payload": {}},
                headers=credential(key),
            )
        finally:
            event.remove(engine.sync_engine, "before_cursor_execute", fail_delivery)
        assert not (await call(client, "GET", env + "/events", 200))["items"]
        assert not (await call(client, "GET", env + "/deliveries", 200))["items"]


@pytest.mark.asyncio
async def test_outbox_worker_retries_and_ignores_duplicate_jobs(app, monkeypatch):
    from uuid import UUID

    from sqlalchemy import select

    from app import dispatch
    from app.db import Session
    from app.models import DeliveryOutbox
    from app.webhooks import Result

    async with browser(app) as client:
        await register(client)
        _, _, env = await hierarchy(client)
        key = await call(client, "POST", env + "/api-keys", 201, {"name": "Publisher"})
        endpoint = await call(
            client,
            "POST",
            env + "/endpoints",
            201,
            {"name": "Test destination", "url": "https://example.invalid"},
        )
        await call(
            client,
            "POST",
            "/endpoints/" + endpoint["id"] + "/subscriptions",
            201,
            {"event_type": "order.created"},
        )
        accepted = await call(
            client,
            "POST",
            "/events",
            202,
            {"event_type": "order.created", "source": "orders", "payload": {}},
            headers=credential(key),
        )
        event_path = "/events/" + accepted["event_id"]
        deliveries = (await call(client, "GET", event_path + "/deliveries", 200))[
            "items"
        ]
        delivery_id = UUID(deliveries[0]["id"])
        delivery_path = "/deliveries/" + str(delivery_id)
        sent = []

        async def destination(delivery, event, timeout):
            sent.append(delivery.id)
            return (
                Result(503, "HTTP_STATUS", True)
                if len(sent) == 1
                else Result(204, None, False)
            )

        monkeypatch.setattr(dispatch, "send", destination)
        async with Session.begin() as db:
            job = await db.scalar(
                select(DeliveryOutbox).where(DeliveryOutbox.delivery_id == delivery_id)
            )
            assert job.sequence == 1 and job.published_at is None
            job.available_at = datetime(1970, 1, 1, tzinfo=UTC)

        from pamqp.commands import Basic

        class Exchange:
            confirmation = None

            async def publish(self, message, **kwargs):
                assert message.message_id == f"{delivery_id}:1"
                assert kwargs["mandatory"] is True
                return self.confirmation

        exchange = Exchange()
        with pytest.raises(dispatch.PublicationNotConfirmed):
            await dispatch.publish_one(exchange)
        async with Session() as db:
            assert (await db.get(DeliveryOutbox, delivery_id)).published_at is None

        exchange.confirmation = Basic.Ack()
        assert await dispatch.publish_one(exchange)
        async with Session() as db:
            assert (await db.get(DeliveryOutbox, delivery_id)).published_at is not None

        assert await dispatch.process(delivery_id, 1)
        pending = await call(client, "GET", delivery_path, 200)
        assert pending["status"] == "RETRY_SCHEDULED" and pending["attempt_count"] == 1
        assert await dispatch.process(delivery_id, 1)
        assert sent == [delivery_id]
        async with Session.begin() as db:
            job = await db.get(DeliveryOutbox, delivery_id)
            assert job.sequence == 2 and job.published_at is None
            job.available_at = datetime.now(UTC) - timedelta(seconds=1)

        assert await dispatch.process(delivery_id, 2)
        assert await dispatch.process(delivery_id, 2)
        assert sent == [delivery_id, delivery_id]
        result = await call(client, "GET", delivery_path, 200)
        assert result["status"] == "DELIVERED" and result["attempt_count"] == 2
        attempts = (await call(client, "GET", delivery_path + "/attempts", 200))[
            "items"
        ]
        assert {row["http_status_code"] for row in attempts} == {503, 204}
