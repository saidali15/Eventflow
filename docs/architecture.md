# Architecture

EventFlow is a modular monolith served by FastAPI. The React console manages state through REST and TanStack Query. PostgreSQL owns tenant state and event history.

```mermaid
flowchart LR
    Console --> API[FastAPI]
    Publishers --> API
    API --> DB[(PostgreSQL)]
```

## Ingestion

`app/api.py` validates the event envelope and delegates to `ingest` in `app/services.py`. The service looks up the public key prefix, verifies the keyed digest, locks the key row, checks environment ancestry, evaluates exact active subscriptions and inserts delivery obligations with destination snapshots. Event, deliveries, key last usage and audit commit as one unit. A failure rolls back the unit, and the API sends 202 after commit. Publishing the same event twice currently creates two records.

A revoked key and in-flight publishing serialize on the key row. A publish committed before revocation remains in history. Routing uses a snapshot taken when its query runs. Membership changes within an organization serialize on the organization row so concurrent admin operations preserve the final owner.

Operational analytics use bounded PostgreSQL aggregates and history tables. Large tenants may eventually require pre-aggregation or partitioning. Offset pagination is bounded and deterministic by timestamp and UUID. Concurrent inserts can shift later pages.

```mermaid
flowchart LR
    Publisher --> Gateway --> API[FastAPI instances]
    API --> DB[(PostgreSQL and outbox)]
    DB --> Relay --> Broker[RabbitMQ] --> Worker --> Destination
    Redis -. coordination .-> Worker
    Worker --> DB
```

The target relay should tolerate duplicate publication. Worker completion, retries and acknowledgements must account for crashes and repeated delivery. No global ordering guarantee is assumed.

## Ingestion capacity and acknowledgment

The ingestion API returns HTTP 202 after PostgreSQL commits the event, its matching delivery rows, the outbox rows and the audit entry. Redis can reject requests above an environment's limit. It does not store accepted event payloads. RabbitMQ receives delivery work after the database transaction commits.

A fixed 10-second buffer would accumulate 10,000 incoming events at 1,000 requests per second. Flushing that buffer in one burst shifts demand to a later point. Acknowledging an in-memory buffer before persistence would also allow accepted events to be lost in a crash. PostgreSQL normally acknowledges a commit after flushing its write-ahead log. It can recover data pages from that log.

Capacity depends on payload size, matching destinations, indexes, storage and contention. Each delivery creates a delivery row plus an outbox row. The current implementation also locks and updates the API-key row in the ingest transaction. A hot key can serialize requests, and this is worth measuring before changing storage architecture. The Redis limiter uses a time window and can admit an initial burst. It works alongside a bounded database connection pool and does not replace explicit ingress backpressure.

Measure p95/p99 ingest latency, admitted and rejected traffic, database connections, lock waits, WAL and disk latency, and outbox age with realistic fan-out. Tune the ingress budget and pool against those observations. If measured requirements exceed the direct-write path, evaluate a durable ingress queue. Confirm persistence before returning 202, bound batch size and maximum wait, and deduplicate retried messages. Queueing absorbs bursts. Sustained ingress must remain within the consumers' durable write capacity.
