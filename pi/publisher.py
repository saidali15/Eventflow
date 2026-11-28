"""Publish JSON to an EventFlow environment using Python's standard library."""

import argparse
from configparser import ConfigParser, Error as ConfigError
import json
import os
import random
import sys
import time
from getpass import getpass
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener
from uuid import UUID, uuid4


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def publish(base_url, key, event, environment_id=None):
    target = urlsplit(base_url)
    if (
        not target.hostname
        or target.username
        or target.password
        or target.query
        or target.fragment
    ):
        raise ValueError("Set EVENTFLOW_API_BASE to the EventFlow HTTPS API URL.")
    if target.scheme != "https" and not (
        target.scheme == "http" and target.hostname in {"localhost", "127.0.0.1", "::1"}
    ):
        raise ValueError("Remote EventFlow publishing requires HTTPS.")
    headers = {
        "Authorization": "Bearer " + key.strip(),
        "Content-Type": "application/json",
    }
    if environment_id:
        headers["X-EventFlow-Environment"] = environment_id
    request = Request(
        base_url.rstrip("/") + "/events",
        data=json.dumps(event, allow_nan=False).encode(),
        headers=headers,
        method="POST",
    )
    with build_opener(NoRedirect()).open(request, timeout=10) as response:
        data = json.loads(response.read(65536))
        if response.status != 202 or data.get("status") != "accepted":
            raise ValueError("EventFlow did not acknowledge the event.")
        return data


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("event_type", nargs="?")
    parser.add_argument("--source")
    parser.add_argument("--payload")
    parser.add_argument("--external-id")
    parser.add_argument(
        "--continuous", action="store_true", help="Publish until Ctrl+C."
    )
    args = parser.parse_args()
    try:
        config = ConfigParser(interpolation=None)
        settings_path = Path(__file__).resolve().with_name("settings.ini")
        config.read(settings_path, encoding="utf-8-sig")
        base = os.getenv("EVENTFLOW_API_BASE") or config.get(
            "publisher", "api_url", fallback=""
        )
        key = os.getenv("EVENTFLOW_PUBLISH_KEY") or config.get(
            "publisher", "api_key", fallback=""
        )
        if not base or "YOUR_" in base:
            raise ValueError(f"Fill in api_url under [publisher] in {settings_path}.")
        if not key and sys.stdin.isatty():
            key = getpass("EventFlow API key (input hidden): ").strip()
        if not key:
            raise ValueError(f"Fill in api_key under [publisher] in {settings_path}.")
        body = json.loads(
            args.payload
            if args.payload is not None
            else config.get("publisher", "payload", fallback="{}")
        )
        if not isinstance(body, dict):
            raise ValueError("Payload must be a JSON object.")
        event = {
            "event_type": args.event_type
            or config.get("publisher", "event_type", fallback="sensor.reading"),
            "source": args.source
            or config.get("publisher", "source", fallback="raspberry-pi"),
            "payload": body,
        }
        if args.external_id:
            event["external_event_id"] = args.external_id
        environment = os.getenv("EVENTFLOW_ENVIRONMENT_ID") or config.get(
            "publisher", "environment_id", fallback=""
        )
        if environment:
            try:
                environment = str(UUID(environment))
            except ValueError:
                raise ValueError(
                    "Leave environment_id blank, or enter the environment UUID."
                ) from None
        if args.continuous:
            minimum = config.getint("publisher", "min_delay_seconds", fallback=3)
            maximum = config.getint("publisher", "max_delay_seconds", fallback=12)
            if not 1 <= minimum <= maximum:
                raise ValueError(
                    "Set delays so 1 <= min_delay_seconds <= max_delay_seconds."
                )
            print(
                f"Publishing every {minimum} to {maximum} seconds. Press Ctrl+C to stop.",
                flush=True,
            )
            while True:
                prefix = args.external_id or "local-test"
                event["external_event_id"] = f"{prefix}-{uuid4().hex}"
                try:
                    data = publish(base, key, event, environment or None)
                    print(
                        f"HTTP 202 | event {data.get('event_id', 'unknown')} | {data.get('created_deliveries', 0)} deliveries",
                        flush=True,
                    )
                except HTTPError as exc:
                    if exc.code != 429 and not 500 <= exc.code < 600:
                        raise
                    with exc:
                        print(
                            f"HTTP {exc.code}. Continuing after a delay.",
                            file=sys.stderr,
                            flush=True,
                        )
                except (URLError, TimeoutError) as exc:
                    print(
                        f"Connection failed: {exc}. Continuing after a delay.",
                        file=sys.stderr,
                        flush=True,
                    )
                time.sleep(random.uniform(minimum, maximum))
        data = publish(base, key, event, environment or None)
    except KeyboardInterrupt:
        print("\nPublisher stopped.", flush=True)
        return 0
    except HTTPError as exc:
        # The API's error envelope contains a safe request ID for troubleshooting.
        with exc:
            print(
                f"HTTP {exc.code} {exc.read(4096).decode(errors='replace')}",
                file=sys.stderr,
            )
        return 1
    except (ConfigError, EOFError, ValueError, URLError, TimeoutError) as exc:
        print(f"Publish failed: {exc}", file=sys.stderr)
        return 1
    print(json.dumps(data, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
