# Staging deployment and release gates

The Compose stack starts Caddy, FastAPI, PostgreSQL, RabbitMQ, Redis, an outbox relay and a worker. Caddy is the only service published to the host. The gateway serves the console and API at the same origin. Bootstrap migrations run before the API and workers start.

## Start the stack

1. Copy `deploy/staging.env.example` to `deploy/staging.env`. Give each secret a distinct random value. Use URL-safe values for service passwords because Compose interpolates them into connection URLs.
2. Set `WEBHOOK_ALLOWED_HOSTS` to a JSON list containing your receiver's public DNS hostname. Keep local staging bound to loopback. The staging database is a fresh volume. Your existing Windows database is separate.
3. From the repository root, validate and start:

   ```text
   docker compose --env-file deploy/staging.env -f deploy/compose.yaml config --quiet
   docker compose --env-file deploy/staging.env -f deploy/compose.yaml up -d --build
   docker compose --env-file deploy/staging.env -f deploy/compose.yaml ps
   ```

4. Open `http://localhost` on the Compose host. Use the publisher there for a loopback check. For a Pi on a different machine, provide a reachable HTTPS EventFlow hostname before publishing from the Pi. Check `/health/ready` and sign into the console. Infrastructure Explorer reports observed database, broker and Redis checks. Relay and worker status reflect a recent process heartbeat while connected to RabbitMQ.
5. Follow the [Raspberry Pi guide](../examples/pi/README.md). The acceptance criteria are an HTTP 202 at the publisher, a signed request committed to the receiver's inbox, and a matching DELIVERED record in the console. Then deliberately return HTTP 503 from a controlled staging receiver to verify the retry path. Restore HTTP 204 and verify the next retry succeeds. Repeat with a terminal response and inspect the failed delivery and broker dead-letter queue.

Redis limits authenticated publish requests per environment using an atomic counter with a 60-second expiry. An exhausted limit returns 429. A configured limiter outage returns 503. PostgreSQL remains the durable source of truth for events, delivery state and retries. Monitor Redis memory and error rates.

## Before internet exposure

- Select a host or managed Kubernetes environment and DNS names for EventFlow and the receiver. Set the HTTPS origin, configure TLS and secure cookies using `APP_ENV=production`, and use an `amqps://` broker URL. The bundled broker and Redis defaults are for isolated staging. Use a controlled private network and review TLS and authentication for internal services.
- Close direct access to backend, broker, database and Redis ports. Restrict outbound webhook traffic at the network layer and review approved destinations. Review anonymous registration and add edge rate limiting before enabling public signups.
- Set up encrypted database backups, prove restoration, establish event and inbox retention, and keep deployment credentials in a secret store.
- Configure service alerts, a synthetic delivery check, and external monitoring. Define rollout, rollback, dependency upgrades and incident ownership. Perform a real HTTPS acceptance run and load test in the intended environment before launch.

The single-host staging stack does not provide high availability. Distributed traces, production monitoring, infrastructure provisioning, workload sizing and restore/failure drills remain release work.


## Windows playground receiver with Docker workers

Run playground/reciver.py on Windows on port 8081. In deploy/staging.env, set APP_ENV=development and WEBHOOK_DOCKER_RECEIVER=true. Rebuild the worker with docker compose up -d --build --no-deps worker using the staging env file and Compose file.

Register http://host.docker.internal:8081/webhooks/payment, /webhooks/inventory, and /webhooks/notification as separate endpoint URLs. The development exception accepts only these three complete URLs. The playground receiver is for local testing and stores incoming events in memory.

Publish a new event after correcting a URL. A replay uses the URL captured when the original delivery was created.

The deployed gateway build hides the demo workspace. The Command Center and Analytics refresh every 10 seconds while visible, and Refresh now updates the selected date range immediately. Event, delivery, and infrastructure views also refresh while open. Development receiver exceptions in staging.env are for the local stack and must be disabled in a public deployment.
