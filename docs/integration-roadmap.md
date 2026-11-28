# Distributed systems integration roadmap

Start with a PostgreSQL transactional outbox. Establish atomic persistence and crash recovery before putting a broker or worker on the critical path. Add capabilities to `app/observability.py` only when the corresponding runtime can report its configuration and health. Plan for at-least-once processing and per-endpoint ordering trade-offs under retries and concurrency.

## 1. Transactional outbox

Close the dual-write gap between PostgreSQL and publication. Transactional write, SKIP LOCKED claims, lease expiry and publisher confirmation.

Insert in app/services.py ingest before commit. Add an outbox table keyed by delivery ID with claim and publication timestamps. Expose backlog age in infrastructure and its topology drawer.

Crash after broker confirmation can duplicate publication. Test forced commit failures, concurrent relays, lost confirms, stale claims and cleanup.

## 2. RabbitMQ

Buffer and route delivery work independently of the API. Durable exchanges and queues, persistence, prefetch, manual acknowledgements and competing consumers.

The outbox relay publishes stable delivery IDs. Keep broker metadata in outbox rows only where needed. Expose queue counts, confirmation rates and age on Infrastructure Explorer.

Test broker restart, lost connections, consumer failover and duplicate messages. Assume at-least-once delivery.

## 3. Distributed workers

Perform outbound webhook delivery with bounded parallelism. Durable state transitions, worker leases, acknowledgements after commit and graceful shutdown.

Use deliveries and attempts in app/models.py. Add leases and lifecycle history. Read attempt and lifecycle data through app/observability.py and the delivery explorer.

Test crashes before send, after send and after outcome commit. A destination may receive duplicates.

## 4. Idempotency

Handle client retries and repeated job consumption safely. Scoped keys, canonical request fingerprints, conflict responses and deduplication windows.

Use reserved Event fields and a unique environment-scoped constraint. Return the original acceptance record for an identical retry. Show conflicts in Developer Studio.

Test concurrent duplicates, conflicting payloads and expiry. Preserve stable delivery IDs.

## 5. Webhook signing

Allow destinations to verify event authenticity and freshness. HMAC-SHA256, timestamp tolerance, stable identifiers and rotation.

Add encrypted endpoint signing keys and version history. Expose authorized rotation controls and verification examples. Workers must revalidate DNS and redirects, verify TLS, apply egress restrictions and redact captured responses.

Test rotated keys, message tampering, replay windows, DNS rebinding and private-network redirects.

## 6. Retries and dead letters

Recover transient delivery failures and retain exhausted obligations. Exponential backoff with jitter, Retry-After, durable due times, retry classification and terminal state.

Use Delivery.next_retry_at and a durable schedule. Add policy and replay audit records. Enable API and UI replay only when authorized and implemented.

Test stale schedules, duplicate triggers, broker recovery, 429s and permanent errors. Free worker capacity between attempts.

### Dead-letter queues and replay

Persist the terminal reason and retain a safe reference to the failed delivery. A dead-letter broker queue is an operational buffer. PostgreSQL owns the replay relationship and audit. Add a scoped replay API and a confirmed action on eligible failures, with stable linkage to the original delivery. Test repeated replay requests and broker loss during replay.

## 7. Redis

Accelerate configuration reads and coordinate limits across processes. Cache-aside, TTL, invalidation, atomic scripts and stampede prevention.

Integrate after the delivery pipeline is measurable. Keep PostgreSQL authoritative. Surface cache and connection health in infrastructure.

Test stale cache, evictions, bad invalidations and Redis loss. Check that database consistency survives.

## 8. Distributed rate limiting and locks

Protect tenants and obtain bounded shared concurrency. Atomic token buckets, expiring leases, fencing and ownership verification.

Use authenticated tenant or endpoint IDs at ingress and workers. Add durable policy configuration, 429 and Retry-After responses, and status in the console.

Test contention, clock skew, lease expiry, stale owners and explicit fail-open or fail-closed behavior.

## 9. Circuit breakers, bulkheads and backpressure

Contain slow destinations and prevent a single tenant from exhausting worker capacity. Failure thresholds, half-open probes, per-endpoint concurrency and queue high-water marks.

Add endpoint policy records and worker scheduling rules. Surface breaker status, rejected traffic and deferred obligations.

Test overloaded tenants and unhealthy endpoints while healthy traffic proceeds. Simulate PostgreSQL and broker bottlenecks.

## 10. Docker, Kubernetes, AWS and Terraform

Build repeatable deployment and independent scaling for API, relay and workers. Container lifecycle, probes, resource limits, network policy, IAM, isolated networking and reproducible infrastructure.

Package processes after local contracts stabilize. Reuse health probes. Evaluate RDS, managed RabbitMQ and Redis, and choose compute based on cost and workload. Externalize secrets and Terraform state.

Exercise termination, rollout, connection pool saturation, backup recovery, AWS failure zones and drift checks.

### Deployment order

1. **Docker** should package the API, relay and worker as independent images. Verify startup, signals, least-privilege users and image provenance.
2. **Kubernetes** should use separate deployments and independent scale triggers. Point readiness at required dependencies and liveness at process health. Test rolling updates and worker shutdown while jobs are in flight.
3. **AWS** should place managed database and broker resources on private networking. Evaluate connection limits, backup restoration and endpoint egress before choosing the compute layer. Test recovery from a service or zone failure.
4. **Terraform** should codify reviewed infrastructure and isolated environment state. Require reviewed plans and test drift. Provisioning has no application schema or browser contract of its own.

## 11. CI/CD

Make verification and deployment repeatable. Reproducible dependency installs, immutable artifacts and controlled schema rollout.

Automate the documented lint, tests, migration checks and builds. Use an isolated PostgreSQL instance and short-lived deployment credentials.

Test migration rollback plans, compatibility during rolling deployments and release promotion.

## 12. Prometheus, Grafana and OpenTelemetry

Measure system behavior and correlate failures across requests, jobs and deliveries. Counters, histograms, percentile aggregation, label cardinality, trace context and sampling.

Instrument API, SQL, relay and worker boundaries. Keep arbitrary event IDs out of metric labels. Expose metrics and trace IDs in analytics, infrastructure and the trace waterfall.

Test propagation across repeated jobs, scrape outages, consistent histogram buckets and sensitive field redaction.

### Instrumentation order

1. **Prometheus** should collect bounded-label metrics from the API and each worker process. Validate histogram buckets and check that tenant, endpoint and event IDs cannot explode label cardinality.
2. **Grafana** should visualize service objectives, queue age and error rates using those metrics. Verify alerts against intentional failures and gaps in collection.
3. **OpenTelemetry** should propagate trace context from ingestion through durable work to the recipient request. Extend delivery diagnostics with an authorized trace lookup and wire the existing Traces page to recorded spans. Verify broken context, sampling and secret redaction.

## 13. MCP

Expose selected operational inspection through a scoped interface. Authorization, schemas, tenant scoping, audit and explicit tool permissions.

Reuse management services for read-only history, endpoint health and queue inspection. Add replay only after its normal API and permissions exist.

Test cross-tenant denial, redaction and audit recording for state-changing tools.

## 14. Load testing and chaos engineering

Find saturation limits and check failure recovery under realistic traffic. Controlled traffic profiles, fault injection, error budgets and capacity modeling.

Use a dedicated environment to measure throughput and latency. Use metrics and dashboards to observe connection pools, queue age, lag and worker recovery. Evaluate partitioning after measuring database growth.

Test bursts, hot tenants, shutdowns, dependency failures, duplicate work and retry amplification without targeting customer systems.

