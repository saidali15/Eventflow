# Security

Human management uses an expiring HS256 JWT in an HttpOnly, SameSite=Strict cookie restricted to `/api/v1`. The backend checks issuer, audience, expiration, active user state and the allowed Origin for management writes. Production requires HTTPS origins and uses Secure cookies. Serve UI and management API on the same origin. Logout clears the cookie. A copied JWT would remain valid until it expires or the signing secret rotates.

Passwords use Argon2id and are compared outside the event loop. API credentials differ from human sessions. They use a random public lookup prefix, a high-entropy secret and a stored HMAC-SHA256 digest keyed by an independent deployment secret. Full keys are returned once with cache disabled. Revocation is durable. Store publisher secrets outside the browser after copying them from the issuance panel.

Organization membership authorizes access to descendants. Unknown and cross-tenant resources return 404. PostgreSQL composite foreign keys restrict delivery associations to one environment. Role mutations serialize to preserve ownership. Views use explicit capability states and the API remains the authorization boundary.

Application logs and audit payloads exclude secrets and customer event bodies. Treat endpoint URLs and payloads as confidential operational data. URL validation allows HTTP and HTTPS and rejects embedded userinfo and fragments. Future workers must also perform DNS and address validation, enforce redirect policy, verify TLS, limit egress and response sizes, and revalidate on delivery. Store webhook signing material in an encrypted retrievable form so the worker can sign messages.

Before public deployment require HTTPS at ingress and add ingress and authentication rate limits, secret rotation procedures, production TLS and origin configuration, migration backups, retention enforcement, tenant scale tests, service monitoring and security review. Under load, bound upstream connections and apply request deadlines in addition to the application's body limits.
