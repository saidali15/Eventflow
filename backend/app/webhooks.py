"""Bounded, signed webhook requests to explicitly allowed HTTPS destinations."""

import asyncio
import hashlib
import hmac
import ipaddress
import json
import socket
from dataclasses import dataclass
from datetime import UTC, datetime
from urllib.parse import urlsplit

import aiohttp
from aiohttp.abc import AbstractResolver

from app.config import settings


class DestinationDenied(Exception):
    pass


class PublicResolver(AbstractResolver):
    async def resolve(self, host, port=0, family=socket.AF_UNSPEC):
        entries = await asyncio.get_running_loop().getaddrinfo(
            host, port, family=family, type=socket.SOCK_STREAM
        )
        addresses = []
        for address_family, _, protocol, _, address in entries:
            ip = ipaddress.ip_address(address[0])
            if not public_address(ip):
                raise DestinationDenied
            addresses.append(
                {
                    "hostname": host,
                    "host": str(ip),
                    "port": port,
                    "family": address_family,
                    "proto": protocol,
                    "flags": socket.AI_NUMERICHOST,
                }
            )
        return addresses

    async def close(self):
        pass


def public_address(ip):
    return ip.is_global and not (
        ip.is_multicast
        or ip.is_reserved
        or ip.is_link_local
        or getattr(ip, "ipv4_mapped", None)
        or getattr(ip, "sixtofour", None)
        or getattr(ip, "teredo", None)
        or getattr(ip, "scope_id", None)
    )


DOCKER_RECEIVER_URLS = frozenset(
    f"http://host.docker.internal:8081/webhooks/{path}"
    for path in ("payment", "inventory", "notification")
)


def validate_target(url):
    config = settings()
    if (
        config.app_env == "development"
        and config.webhook_docker_receiver
        and url in DOCKER_RECEIVER_URLS
    ):
        return True
    if (
        config.app_env == "development"
        and config.webhook_local_receiver
        and url == "http://127.0.0.1:8081/webhooks/eventflow"
    ):
        return False
    target = urlsplit(url)
    allowed = {name.lower().rstrip(".") for name in config.webhook_allowed_hosts}
    host = target.hostname
    if (
        target.scheme != "https"
        or not host
        or host not in allowed
        or target.username is not None
        or target.password is not None
        or target.fragment
        or target.port not in (443, None)
    ):
        raise DestinationDenied
    try:
        ip = ipaddress.ip_address(host)
    except ValueError:
        return False
    if not public_address(ip):
        raise DestinationDenied
    return False


def signing_secret(endpoint_id):
    master = settings().webhook_signing_key
    if master is None:
        raise RuntimeError("Webhook signing is not configured")
    return hmac.new(
        master.get_secret_value().encode(),
        f"eventflow:v1:{endpoint_id}".encode(),
        hashlib.sha256,
    ).hexdigest()


def signature(secret, stamp, delivery_id, body):
    message = f"{stamp}.{delivery_id}.".encode() + body
    return "v1=" + hmac.new(secret.encode(), message, hashlib.sha256).hexdigest()


@dataclass(frozen=True)
class Result:
    status: int | None
    error: str | None
    retry: bool
    retry_after: int = 0


async def send(delivery, event, timeout_seconds) -> Result:
    try:
        docker_receiver = validate_target(delivery.target_url)
        body = json.dumps(
            {
                "id": str(event.id),
                "type": event.event_type,
                "source": event.source,
                "external_event_id": event.external_event_id,
                "created_at": event.created_at.isoformat(),
                "payload": event.payload,
            },
            separators=(",", ":"),
            ensure_ascii=False,
        ).encode()
        stamp = str(int(datetime.now(UTC).timestamp()))
        delivery_id = str(delivery.id)
        headers = {
            "Content-Type": "application/json",
            "X-EventFlow-Delivery": delivery_id,
            "X-EventFlow-Timestamp": stamp,
            "X-EventFlow-Signature": signature(
                signing_secret(delivery.endpoint_id), stamp, delivery_id, body
            ),
        }
        connector = aiohttp.TCPConnector(
            resolver=None if docker_receiver else PublicResolver(), use_dns_cache=False
        )
        async with aiohttp.ClientSession(
            connector=connector,
            timeout=aiohttp.ClientTimeout(total=timeout_seconds),
            trust_env=False,
            auto_decompress=False,
        ) as client:
            async with client.post(
                delivery.target_url, data=body, headers=headers, allow_redirects=False
            ) as response:
                status = response.status
                delay = response.headers.get("Retry-After", "")
                retry_after = (
                    min(int(delay), 3600)
                    if delay.isascii() and delay.isdigit() and len(delay) <= 8
                    else 0
                )
                return Result(
                    status,
                    None if 200 <= status < 300 else "HTTP_STATUS",
                    status in (408, 425, 429) or 500 <= status < 600,
                    retry_after,
                )
    except (DestinationDenied, ValueError):
        return Result(None, "DESTINATION_DENIED", False)
    except aiohttp.ClientSSLError:
        return Result(None, "TLS_FAILURE", False)
    except (aiohttp.ClientError, TimeoutError, OSError):
        return Result(None, "CONNECTION_FAILURE", True)
