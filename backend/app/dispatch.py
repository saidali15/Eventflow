"""Run as separate processes with python -m app.dispatch relay|worker."""

import argparse
import asyncio
import logging
import random
from datetime import UTC, datetime, timedelta
from uuid import UUID

import aio_pika
from pamqp.commands import Basic
from sqlalchemy import func, select
from sqlalchemy.exc import SQLAlchemyError

from app.config import settings
from app.coordination import heartbeat, redis_client
from app.db import Session, engine
from app.models import (
    Attempt,
    Delivery,
    DeliveryOutbox,
    Endpoint,
    Environment,
    Event,
    Organization,
    Project,
)
from app.webhooks import send

QUEUE = "eventflow.deliveries.v1"
DEAD = "eventflow.deliveries.dead.v1"
log = logging.getLogger("eventflow.dispatch")


async def broker():
    config = settings()
    if config.rabbitmq_url is None:
        raise RuntimeError("RABBITMQ_URL is required")
    connection = await aio_pika.connect_robust(config.rabbitmq_url.get_secret_value())
    try:
        channel = await connection.channel(
            publisher_confirms=True, on_return_raises=True
        )
        await channel.set_qos(prefetch_count=1)
        await channel.declare_queue(DEAD, durable=True)
        queue = await channel.declare_queue(
            QUEUE,
            durable=True,
            arguments={
                "x-dead-letter-exchange": "",
                "x-dead-letter-routing-key": DEAD,
            },
        )
        return connection, channel.default_exchange, queue
    except BaseException:
        await connection.close()
        raise


class PublicationNotConfirmed(Exception):
    pass


async def publish_one(exchange):
    async with Session.begin() as db:
        item = await db.scalar(
            select(DeliveryOutbox)
            .where(
                DeliveryOutbox.published_at.is_(None),
                DeliveryOutbox.available_at <= func.now(),
            )
            .order_by(DeliveryOutbox.available_at, DeliveryOutbox.delivery_id)
            .limit(1)
            .with_for_update(skip_locked=True)
        )
        if item is None:
            return False
        confirmation = await exchange.publish(
            aio_pika.Message(
                str(item.delivery_id).encode(),
                headers={"sequence": item.sequence},
                message_id=f"{item.delivery_id}:{item.sequence}",
                delivery_mode=aio_pika.DeliveryMode.PERSISTENT,
            ),
            routing_key=QUEUE,
            mandatory=True,
            timeout=5,
        )
        if not isinstance(confirmation, Basic.Ack):
            raise PublicationNotConfirmed
        item.published_at = datetime.now(UTC)
    return True


async def process(delivery_id, sequence):
    async with Session.begin() as db:
        delivery = await db.get(Delivery, delivery_id, with_for_update=True)
        if delivery is None:
            return True
        if delivery.status == "FAILED":
            return sequence != delivery.attempt_count
        if (
            delivery.status in {"DELIVERED", "CANCELLED"}
            or sequence != delivery.attempt_count + 1
        ):
            return True
        job = await db.get(DeliveryOutbox, delivery_id)
        if (
            job is None
            or job.sequence != sequence
            or job.available_at > datetime.now(UTC)
        ):
            return True
        endpoint, env_state, project_state, org_state = (
            await db.execute(
                select(
                    Endpoint, Environment.status, Project.status, Organization.status
                )
                .join(Environment, Endpoint.environment_id == Environment.id)
                .join(Project, Environment.project_id == Project.id)
                .join(Organization, Project.organization_id == Organization.id)
                .where(Endpoint.id == delivery.endpoint_id)
            )
        ).one()
        delivery.next_retry_at = None
        if any(
            state != "ACTIVE"
            for state in (endpoint.status, env_state, project_state, org_state)
        ):
            delivery.status = "CANCELLED"
            delivery.completed_at = datetime.now(UTC)
            return True
        event = await db.get(Event, delivery.event_id)
        started = datetime.now(UTC)
        result = await send(delivery, event, endpoint.timeout_seconds)
        ended = datetime.now(UTC)
        db.add(
            Attempt(
                delivery_id=delivery.id,
                attempt_number=sequence,
                status="FAILED" if result.error else "DELIVERED",
                http_status_code=result.status,
                error_code=result.error,
                finished_at=ended,
                duration_ms=max(0, int((ended - started).total_seconds() * 1000)),
            )
        )
        delivery.attempt_count = sequence
        delivery.last_attempt_at = started
        if result.error is None:
            delivery.status = "DELIVERED"
        elif (
            result.retry
            and sequence - job.first_sequence + 1 < settings().webhook_max_attempts
        ):
            delay = max(
                result.retry_after, random.uniform(0.5, 1.0) * min(300, 2**sequence)
            )
            next_retry = ended + timedelta(seconds=delay)
            # Refresh after the relay's publication transaction before clearing the marker.
            await db.refresh(job, with_for_update=True)
            job.sequence = sequence + 1
            job.available_at = next_retry
            job.published_at = None
            delivery.next_retry_at = next_retry
            delivery.status = "RETRY_SCHEDULED"
            return True
        else:
            delivery.status = "FAILED"
        delivery.completed_at = ended
        return delivery.status == "DELIVERED"


async def consume(queue):
    async with queue.iterator() as messages:
        async for message in messages:
            try:
                delivery_id = UUID(message.body.decode("ascii"))
                sequence = (message.headers or {}).get("sequence")
                if type(sequence) is not int or sequence < 1:
                    raise ValueError
            except (ValueError, UnicodeError):
                await message.reject(requeue=False)
                continue
            try:
                acknowledged = await process(delivery_id, sequence)
            except Exception as exc:
                log.warning("Delivery transaction failed: %s", type(exc).__name__)
                await asyncio.sleep(1)
                await message.nack(requeue=True)
                continue
            if acknowledged:
                await message.ack()
            else:
                await message.reject(requeue=False)


async def run_connected(mode, exchange, queue):
    if mode == "worker":
        await consume(queue)
        return
    while True:
        if not await publish_one(exchange):
            await asyncio.sleep(1)


async def run(mode):
    try:
        while True:
            try:
                connection, exchange, queue = await broker()
                async with connection:
                    pulse = asyncio.create_task(heartbeat(mode, connection))
                    try:
                        await run_connected(mode, exchange, queue)
                    finally:
                        pulse.cancel()
                        await asyncio.gather(pulse, return_exceptions=True)
            except (
                OSError,
                TimeoutError,
                SQLAlchemyError,
                PublicationNotConfirmed,
                aio_pika.exceptions.AMQPException,
            ) as exc:
                log.warning("Dispatch connection failed: %s", type(exc).__name__)
                await asyncio.sleep(3)
    finally:
        await engine.dispose()
        client = redis_client()
        if client is not None:
            await client.aclose()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=["relay", "worker"])
    logging.basicConfig(level=logging.INFO)
    try:
        asyncio.run(run(parser.parse_args().mode))
    except KeyboardInterrupt:
        pass
