# Raspberry Pi publisher and webhook receiver

Both programs use only the Python standard library. They can also run on a Linux VM. The publisher can run from any device with outbound access to your EventFlow API. For delivery from EventFlow's worker, the receiver needs a publicly resolvable hostname and publicly trusted HTTPS. A Pi behind NAT needs a reachable HTTPS ingress. EventFlow deliberately denies private and loopback delivery targets.

## 1. Start the receiver

In EventFlow, create an endpoint using `https://YOUR_RECEIVER_HOST/webhooks/eventflow`, add the hostname to EventFlow's `WEBHOOK_ALLOWED_HOSTS`, and subscribe the endpoint to `sensor.reading`. Once dispatch is configured, use **Show signing secret** on the endpoint details page.

On the Pi, set the endpoint-specific secret in the receiver process environment. For a temporary test from this directory:

```sh
read -r -s EVENTFLOW_RECEIVER_SECRET
export EVENTFLOW_RECEIVER_SECRET
python3 receiver.py
```

The receiver listens on `127.0.0.1:8081`. Use the supplied Caddyfile with your own hostname substituted for `{$EVENTFLOW_RECEIVER_HOST}`; point DNS at your HTTPS proxy and make its ports 80 and 443 reachable. Use the supplied systemd unit for persistent operation. Install `receiver.py` under `/opt/eventflow-pi`, create a system account called `eventflow-receiver`, put `EVENTFLOW_RECEIVER_SECRET=…` in a root-owned `/etc/eventflow-receiver.env` with mode 0600, and install the service unit. Run `sudo systemctl daemon-reload` and `sudo systemctl enable --now eventflow-receiver`.

The receiver verifies the signature and timestamp before storage. A successful POST to `/webhooks/eventflow` returns 204 after committing to SQLite. Repeated delivery IDs return 204 and keep one record. Configure inbox storage retention before continuous operation. Use `python3 -m unittest discover -s .` to run the example tests.

## 2. Publish an event

Use a key from the same active EventFlow environment as the endpoint. From the Pi or VM:

```sh
export EVENTFLOW_API_BASE=https://YOUR_EVENTFLOW_HOST/api/v1
read -r -s EVENTFLOW_PUBLISH_KEY
export EVENTFLOW_PUBLISH_KEY
python3 publisher.py sensor.reading --source raspberry-pi --payload '{"temperature_c":23.6}' --external-id pi-reading-001
```

HTTP 202 means EventFlow committed the event. Verify the event in **Event Stream**, then open its delivery and check for **DELIVERED** and a recorded HTTP 204 attempt. Inspect the receiver SQLite inbox to confirm the persisted payload. A receiver behind this example intentionally accepts at-least-once sends by delivery ID. If you need a manual replay to repeat downstream business work, define separate replay semantics at the consumer.


## Exercise failures in staging

Restart the test receiver with `EVENTFLOW_TEST_REPLY=503` and publish a fresh event. A correctly signed request returns 503 without writing an inbox row. Clear the variable and restart before the attempts are exhausted. The delivery should eventually show HTTP 204 and DELIVERED. Set `EVENTFLOW_TEST_REPLY=422` for a terminal failure test, then clear it and use admin replay. Keep the variable unset in normal operation.
