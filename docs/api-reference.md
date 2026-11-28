# API reference

The management API uses `/api/v1`, the session cookie, and an approved Origin on mutations. Every example path below is relative to this prefix. Publishing uses `Authorization: Bearer ef_<prefix>.<secret>`. The credential selects the environment. An optional `X-EventFlow-Environment` header asserts the expected environment. A mismatch returns 403 and persists no event. Open `/docs` for live OpenAPI documentation.

| Resource | Methods and paths |
| --- | --- |
| Authentication | POST `/auth/register`, `/auth/login`, `/auth/logout`; GET `/auth/me` |
| Organizations | GET/POST `/organizations`; GET/PATCH `/organizations/{id}` |
| Team | GET/POST `/organizations/{id}/members`; PATCH/DELETE `/organizations/{id}/members/{member_id}` |
| Projects | GET/POST `/organizations/{id}/projects`; GET/PATCH `/projects/{id}` |
| Environments | GET/POST `/projects/{id}/environments`; GET/PATCH `/environments/{id}` |
| Credentials | GET/POST `/environments/{id}/api-keys`; DELETE `/api-keys/{id}` |
| Endpoints | GET/POST `/environments/{id}/endpoints`; GET/PATCH `/endpoints/{id}` |
| Subscriptions | GET/POST `/endpoints/{id}/subscriptions`; GET `/environments/{id}/subscriptions`; PATCH/DELETE `/subscriptions/{id}` |
| Events | POST `/events`; GET `/environments/{id}/events`, `/events/{id}`, `/events/{id}/deliveries` |
| Deliveries | GET `/environments/{id}/deliveries`, `/deliveries/{id}`, `/deliveries/{id}/attempts` |
| Analytics | GET `/environments/{id}/analytics` |
| Audit | GET `/organizations/{id}/audit` |
| Infrastructure | GET `/infrastructure` |
| Public probes | GET `/health/live`, `/health/ready` on the bare host |

Registration accepts `email`, `full_name` and a password of at least 12 characters. Login accepts email and password. Organization, project and environment creation accept name and slug. Projects additionally accept description. Their PATCH routes accept these fields and ACTIVE/INACTIVE status. Endpoint inputs accept name, HTTP(S) URL, description, timeout in seconds and status. Subscriptions take an exact event type and optional activation Boolean. Key issuance accepts a name and optional future timezone-aware expiration. Team additions take a registered email and role.

| Role | Access |
| --- | --- |
| VIEWER | Read organization resources, event and delivery history, and analytics |
| MEMBER | Viewer access plus endpoints and subscription mutations |
| ADMIN | Member access plus management of keys, projects, environments, organization fields, audits and lower roles |
| OWNER | Admin access plus management of ADMIN and OWNER memberships, subject to the final-owner invariant |

Publish `{"event_type":"order.created","source":"orders","payload":{"order_id":"ORD-1001"}}`. Optional `external_event_id` is informational. A successful response has HTTP 202 and `event_id`, `status`, `matched_endpoints`, `created_deliveries` and `delivery_processing_enabled`.

History responses contain `items`, `offset`, `limit` and `has_more`. Limits are 1–100. Events support `search`, `event_type`, `source`, `start`, `end` and `sort`. Deliveries support `status`, `endpoint_id`, `event_type`, `start` and `end`. Audit supports `action` and `resource_type`. Times are inclusive at start and exclusive at end. Analytics accepts a window of up to 30 days and returns counts, bucketed traffic, UTC heatmap cells, capped historical routing groups and recent events.

Errors return `{"error":{"code":"...","message":"...","request_id":"..."}}` with the same correlation ID in `X-Request-ID`. Common statuses are 401, 403, 404, 409, 413, 422 and 503.
