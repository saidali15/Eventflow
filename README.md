# EventFlow

**Reliable events. Intelligent delivery.**

EventFlow is a multi-tenant event ingestion and webhook delivery platform. Publishers send business, device, or infrastructure events using environment-scoped keys. The React console shows event streams, subscription routing, delivery attempts, replay, and operational analytics.

## Architecture

```mermaid
flowchart LR
    Publisher[Event publisher] --> Gateway[Caddy gateway]
    Console[React console] --> Gateway
    Gateway --> API[FastAPI]
    API -->|Event + deliveries + outbox in one commit| DB[(PostgreSQL)]
    API -. Publishing limit .-> Redis[(Redis)]
    DB -->|Due outbox rows| Relay[Outbox relay]
    Relay -->|Persistent jobs with publisher confirms| Rabbit[RabbitMQ]
    Rabbit --> Worker[Delivery worker]
    Worker -->|Signed webhook| Receiver[Customer receiver]
    Worker -->|Attempts and retry schedule| DB
    Worker -->|Terminal failures| Dead[Dead-letter queue]
    Relay -. Heartbeat .-> Redis
    Worker -. Heartbeat .-> Redis
```

The API returns HTTP 202 after PostgreSQL commits. The relay publishes jobs from the outbox. Workers record attempts before acknowledging messages. Transient failures receive a scheduled retry, and an admin can replay a terminally failed delivery. The receiver should deduplicate by delivery ID because a request can be sent again after a crash.

## Run with Docker Compose

Copy `deploy/staging.env.example` to `deploy/staging.env`, set independent credentials, and configure the HTTPS receiver hosts you control. Then run:

```sh
docker compose --env-file deploy/staging.env -f deploy/compose.yaml up -d --build
```

Open [the local console](http://localhost) and check [API readiness](http://localhost/health/ready). The staging stack is loopback-bound by default. See the [deployment guide](docs/staging-deployment.md) for public deployment requirements and the [delivery guide](docs/webhook-delivery.md) for the receiver contract.

## Local development

You need Python 3.12, PostgreSQL 16 or a compatible PostgreSQL version with `date_bin`, and Node.js 22.12 or later in the 22.x line. See [development guide](docs/development-guide.md) for database setup and fixture configuration.

1. Copy root `.env.example` to `.env`. Set `DATABASE_URL` and generate two independently random secrets. Run `python -c "import secrets; print(secrets.token_urlsafe(48))"` twice.
2. From `backend`, create a virtual environment with `py -3.12 -m venv .venv` on Windows or `python3.12 -m venv .venv` on Unix. Activate it and install:
   ```text
   python -m pip install -r requirements.lock
   python -m pip install --no-deps --no-build-isolation -e .
   alembic upgrade head
   uvicorn app.main:app --reload --no-access-log
   ```
3. From `frontend`:
   ```text
   npm ci
   npm run dev
   ```
4. Open http://localhost:5173. Register and follow the workspace setup links. For the isolated presentation workspace, use `/demo`. Set `VITE_DEMO_ENABLED=false` to disable it.

Vite proxies `/api` and OpenAPI documentation to the local backend. For a built deployment, route `/api`, `/docs`, and `/openapi.json` to FastAPI on the console origin and serve `index.html` for client-side routes. FastAPI reference is at `/docs` on the backend.

## Verify

- Backend from `backend` after activating its environment: `ruff check app tests migrations`, `python -m pytest`.
- PostgreSQL integration: configure a migrated isolated database ending in `_test`, set `APP_ENV=test` and `EVENTFLOW_INTEGRATION=1`, then run pytest again.
- Frontend from `frontend`: `npm run typecheck`, `npm run lint`, `npm test`, `npm run build`.
- Browser acceptance: run the API and console against an isolated evaluation database, then use `npm run e2e`. See the development guide for setup and screenshots.

## Repository

- `backend/app` contains configuration, persistence models, API routes, security, ingestion and observability.
- `backend/migrations` contains the baseline PostgreSQL schema.
- `backend/tests` contains validation and database-backed tests.
- `frontend/src` contains navigation, management workflows, explorers, charts, Developer Studio and demo views.
- `frontend/tests` contains browser acceptance tests.
- `docs` contains architecture, database, API, development, design, security and future integration notes.

The frontend uses React 19, TypeScript 5.7, Vite 6, Tailwind 4, ECharts 6, React Flow 12 and Monaco 0.52. The backend uses FastAPI 0.140, SQLAlchemy 2.0, asyncpg 0.30, Alembic 1.14 and Pydantic 2.10. The lockfiles record resolved dependency versions.

The optional delivery runtime adds a transactional outbox, RabbitMQ and signed HTTPS delivery. See [architecture](docs/architecture.md), [API contracts](docs/api-reference.md), [security](docs/security.md) and [integration roadmap](docs/integration-roadmap.md) before extending or deploying the foundation.

## Run the delivery pipeline

See [Webhook delivery](docs/webhook-delivery.md) for RabbitMQ, the relay, the worker, retries, signing and replay.

## Staging and Raspberry Pi

See [Staging deployment](docs/staging-deployment.md) for the gateway and service stack, and [Raspberry Pi examples](examples/pi/README.md) for publishing and verifying signed delivery.
