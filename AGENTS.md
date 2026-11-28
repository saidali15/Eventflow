# EventFlow

Run backend commands from `backend` and npm commands from `frontend`. See the README for startup and isolated test configuration.

- Keep FastAPI routes versioned and async. Validate client input explicitly, authorize management through organization membership, and derive publisher scope from the authenticated key.
- Resolve events and destinations within their environment. Keep event insertion, delivery insertion, key usage and the ingestion audit in one transaction.
- Never put complete credentials, password hashes or raw event payloads in logs or audits.
- Keep React requests tenant-aware. Keep demo fixture code isolated from authenticated data.
- The optional relay and worker implement durable outbox publication, signed HTTPS delivery, retries and replay. Keep them separate from the API, use an explicit destination allowlist, and test against isolated services.
- Run `ruff check app tests migrations`, `python -m pytest`, and `npm run lint`, `npm run typecheck`, `npm test`, `npm run build`. Use a dedicated PostgreSQL database ending in `_test` for integration tests.
