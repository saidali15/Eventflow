# Webhook delivery

EventFlow writes a publication record for each new matching delivery in the same PostgreSQL transaction as the accepted event. Existing pending deliveries predate dispatch and stay in history. The migration deliberately does not enqueue historical payloads.

## Run locally

1. Start PostgreSQL. In `backend`, install the pinned packages and run `python -m alembic upgrade head`.
2. Start a RabbitMQ server and create a dedicated user and vhost. For a local container, the example below binds the broker to loopback. Choose a URL-safe password and replace the placeholder before running.

   ```text
   docker run --name eventflow-rabbitmq -d -p 127.0.0.1:5672:5672 -e RABBITMQ_DEFAULT_USER=eventflow -e RABBITMQ_DEFAULT_PASS=YOUR_LOCAL_PASSWORD -e RABBITMQ_DEFAULT_VHOST=eventflow -v eventflow-rabbitmq:/var/lib/rabbitmq rabbitmq:4
   ```

3. Add `RABBITMQ_URL=amqp://eventflow:YOUR_LOCAL_PASSWORD@127.0.0.1:5672/eventflow` to the project-root `.env`. Add `WEBHOOK_SIGNING_KEY` as a new random secret of at least 32 characters. Set `WEBHOOK_ALLOWED_HOSTS=["your-controlled-webhook.example"]` to the exact hostnames you own and want EventFlow to contact. Restart API, relay and worker after updating configuration.
4. In separate terminals, from `backend`, start the relay and worker. On the current Windows checkout, use `.venv-local\Scripts\python.exe` for `python`.

   ```text
   python -m app.dispatch relay
   python -m app.dispatch worker
   ```

5. Register an allowed HTTPS endpoint with a valid certificate. Configure a subscription, publish an event and open its delivery details. The Attempts tab shows the recorded HTTP status and duration. Failed deliveries can be replayed by an admin after correcting the destination.

Without broker configuration, ingestion still accepts events and stages outbox records. Enabling a relay later can send those newly staged records. Review the allowed hosts and staged workload before starting it.

## Receiver contract

An endpoint admin can copy the signing secret from the endpoint details. Verify the `X-EventFlow-Signature` value by computing HMAC-SHA256 with that secret over the raw request bytes prefixed with `<timestamp>.<delivery-id>.`. Read the timestamp and delivery ID from `X-EventFlow-Timestamp` and `X-EventFlow-Delivery`. The signature starts with `v1=` followed by lowercase hex. Use constant-time comparison, reject stale timestamps and deduplicate by delivery ID. Treat a deliberate replay as another send of the same delivery ID. The master key derives endpoint-specific secrets and rotating it changes all secrets at once.

## Reliability and limits

The relay claims work with PostgreSQL row locks and publishes a persistent message using RabbitMQ publisher confirms. The worker acknowledges only after committing the attempt. PostgreSQL schedules retry eligibility and the relay republishes when due. The worker ignores stale sequence numbers. Only HTTPS on port 443 is accepted. DNS results must be publicly routable, and the request connects to a validated address, checks TLS and follows no redirects. Production still needs firewall egress controls and independent security review.

A crash after the recipient processes a request but before the database commits can cause another send. A worker holds a database row lock and connection across the bounded HTTP request. Each worker process handles one job at a time. Use a controlled destination and bound concurrency before scaling. Broker health, worker presence, central alerting, dedicated replay idempotency keys and independent endpoint secret rotation remain follow-up work.
