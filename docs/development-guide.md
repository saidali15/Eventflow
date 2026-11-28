# Development guide

Create a local PostgreSQL role and database as a database administrator. The development role owns only its database. Use psql's password prompt.

```sql
CREATE ROLE eventflow LOGIN;
\password eventflow
CREATE DATABASE eventflow OWNER eventflow;
CREATE DATABASE eventflow_test OWNER eventflow;
```

Use a URL of the form `postgresql+asyncpg://eventflow:<encoded-password>@127.0.0.1:5432/eventflow`. URL-encode special characters in the password. Run commands in the README from the corresponding application directories.

For integration tests, set `APP_ENV=test`, `EVENTFLOW_INTEGRATION=1`, and a `DATABASE_URL` pointing to `eventflow_test`, then run `alembic upgrade head` and `python -m pytest`. The tests generate unique tenants and retain their records. They never truncate tables. Use a dedicated test database so these fixtures have no contact with customer data.

Run `alembic check` to compare the migrated schema to SQLAlchemy metadata. Review new revisions before applying them. `alembic upgrade head --sql` emits a reviewable SQL script.

Browser tests require the backend and Vite running against the isolated evaluation database. Run `npx playwright install chromium` once or set `EVENTFLOW_BROWSER` to an available Chromium executable. The default console URL is `http://localhost:5173`. Set `EVENTFLOW_CONSOLE` if you use another address and add its origin to `CORS_ORIGINS`. Run `npm run e2e`. To verify the built bundle, run `npm run build` and use `npm exec -- vite preview --host localhost --port 5173 --strictPort` in place of the developer server. Playwright screenshots and execution artifacts belong in `frontend/test-results`.

Update dependencies through the project manifests and lockfiles. Keep credentials in local environment files or secret storage. Local API logs emit request ID, route template, HTTP status and duration. Use `--no-access-log` for Uvicorn to avoid logging raw URLs.
