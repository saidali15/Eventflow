"""Publish JSON to an EventFlow environment using Python's standard library."""

import argparse
import json
import os
import sys
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener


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
    parser.add_argument("event_type")
    parser.add_argument("--source", default="raspberry-pi")
    parser.add_argument("--payload", default="{}")
    parser.add_argument("--external-id")
    args = parser.parse_args()
    try:
        body = json.loads(args.payload)
        if not isinstance(body, dict):
            raise ValueError("--payload must be a JSON object")
        event = {"event_type": args.event_type, "source": args.source, "payload": body}
        if args.external_id:
            event["external_event_id"] = args.external_id
        data = publish(
            os.environ["EVENTFLOW_API_BASE"],
            os.environ["EVENTFLOW_PUBLISH_KEY"],
            event,
            os.getenv("EVENTFLOW_ENVIRONMENT_ID"),
        )
    except HTTPError as exc:
        # The API's error envelope contains a safe request ID for troubleshooting.
        with exc:
            print(
                f"HTTP {exc.code} {exc.read(4096).decode(errors='replace')}",
                file=sys.stderr,
            )
        return 1
    except KeyError as exc:
        print(f"Missing environment variable {exc.args[0]}", file=sys.stderr)
        return 1
    except (ValueError, URLError, TimeoutError) as exc:
        print(f"Publish failed: {exc}", file=sys.stderr)
        return 1
    print(json.dumps(data, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
