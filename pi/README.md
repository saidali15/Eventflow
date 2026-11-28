# EventFlow on a Raspberry Pi

Copy settings.example.ini to settings.ini if it does not exist. Open settings.ini. On a publishing Pi, fill in api_url and api_key under [publisher]. Edit the sample payload as needed. Use the EventFlow URL ending in /api/v1.

    python3 publisher.py

On a receiving Pi, fill in signing_secret under [receiver]. In EventFlow, open the relevant endpoint and select Show signing secret. Leave the port at 8081 unless your HTTPS proxy uses another port.

    python3 receiver.py

The receiver listens on loopback at /webhooks/eventflow. Put a publicly reachable HTTPS proxy in front of it and register the public URL in EventFlow with a sensor.reading subscription. The current EventFlow worker rejects private Wi-Fi addresses. For proxy setup, see ../examples/pi/README.md.

Fill only the section needed on each Pi. Keep settings.ini private. The publisher and receiver still support environment variables for managed deployments.

## Same-PC delivery test

Run FastAPI, the relay, the worker, and the receiver directly on the Windows host. If you use Docker for RabbitMQ, publish its broker port on Windows loopback. A worker inside a container sees its own loopback, so this exact receiver URL is for a Windows-host worker.

In the project-root .env, set APP_ENV=development, WEBHOOK_LOCAL_RECEIVER=true, and your RABBITMQ_URL. Generate an independent signing key with `python -c "import secrets; print(secrets.token_urlsafe(48))"` and put it in WEBHOOK_SIGNING_KEY. Restart the API so the endpoint details can show the endpoint-specific signing secret.

Create the endpoint http://127.0.0.1:8081/webhooks/eventflow in the same environment as the publishing key. Subscribe it to the event_type in settings.ini. Open its detail page and copy the endpoint signing secret. Run python receiver.py and paste the secret when prompted, or save it under [receiver] in settings.ini.

With RabbitMQ running, launch python -m app.dispatch relay and python -m app.dispatch worker from backend using its virtual-environment Python. Leave those processes and the receiver running while you publish.

From pi, run python publisher.py --continuous. The first event is sent immediately, then it waits a random interval between min_delay_seconds and max_delay_seconds. The publisher and receiver each stop with Ctrl+C. Look for HTTP 202 in the publisher, HTTP 204 in the receiver, and DELIVERED in EventFlow.

