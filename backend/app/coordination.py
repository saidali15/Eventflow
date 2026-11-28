"""Optional shared ingress limits and dispatch liveness."""

import asyncio
from functools import lru_cache

from redis.asyncio import Redis
from redis.exceptions import RedisError

from app.config import settings
from app.security import Problem

RATE_SCRIPT = """
local value = redis.call('INCR', KEYS[1])
if value == 1 then
    redis.call('EXPIRE', KEYS[1], ARGV[1])
end
return value
"""


@lru_cache
def redis_client():
    url = settings().redis_url
    if url is None:
        return None
    return Redis.from_url(
        url.get_secret_value(), socket_timeout=1, socket_connect_timeout=1
    )


async def limit_publisher(environment_id):
    client = redis_client()
    if client is None:
        return
    try:
        async with asyncio.timeout(2):
            count = await client.eval(
                RATE_SCRIPT, 1, f"eventflow:ingress:{environment_id}", 60
            )
    except (RedisError, TimeoutError):
        raise Problem(
            503, "RATE_LIMIT_UNAVAILABLE", "The publishing rate limiter is unavailable."
        ) from None
    if count > settings().publish_requests_per_minute:
        raise Problem(
            429, "RATE_LIMIT_EXCEEDED", "The environment publishing limit was reached."
        )


async def heartbeat(mode, connection):
    client = redis_client()
    if client is None:
        return
    while True:
        try:
            async with asyncio.timeout(2):
                if connection.connected.is_set():
                    await client.set(f"eventflow:heartbeat:{mode}", "1", ex=30)
        except (RedisError, TimeoutError):
            pass
        await asyncio.sleep(8)


async def coordination_health():
    client = redis_client()
    if client is None:
        return "Not configured", {}
    try:
        async with asyncio.timeout(2):
            relay, worker = await client.mget(
                "eventflow:heartbeat:relay", "eventflow:heartbeat:worker"
            )
    except (RedisError, TimeoutError):
        return "Unavailable", {}
    return "Operational", {
        "Outbox relay": "Operational" if relay else "Unknown",
        "Delivery workers": "Operational" if worker else "Unknown",
    }
