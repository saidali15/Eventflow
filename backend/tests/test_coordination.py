from types import SimpleNamespace
from uuid import uuid4

import pytest
from redis.exceptions import RedisError

from app import coordination
from app.security import Problem


@pytest.mark.asyncio
async def test_ingress_limit_scopes_counter_to_environment(monkeypatch):
    environment_id = uuid4()

    class Counter:
        calls = 0

        async def eval(self, script, keys, key, expiry):
            assert "INCR" in script and "EXPIRE" in script
            assert (keys, key, expiry) == (1, f"eventflow:ingress:{environment_id}", 60)
            self.calls += 1
            return self.calls

    counter = Counter()
    monkeypatch.setattr(coordination, "redis_client", lambda: counter)
    monkeypatch.setattr(
        coordination, "settings", lambda: SimpleNamespace(publish_requests_per_minute=1)
    )
    await coordination.limit_publisher(environment_id)
    with pytest.raises(Problem) as error:
        await coordination.limit_publisher(environment_id)
    assert error.value.status == 429


@pytest.mark.asyncio
async def test_configured_redis_failure_rejects_publish(monkeypatch):
    class Offline:
        async def eval(self, *args):
            raise RedisError("test outage")

    monkeypatch.setattr(coordination, "redis_client", Offline)
    with pytest.raises(Problem) as error:
        await coordination.limit_publisher(uuid4())
    assert error.value.status == 503
