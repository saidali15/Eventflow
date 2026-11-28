# Database design

```mermaid
erDiagram
    USERS ||--o{ ORGANIZATION_MEMBERS : joins
    ORGANIZATIONS ||--o{ ORGANIZATION_MEMBERS : grants
    ORGANIZATIONS ||--o{ PROJECTS : owns
    PROJECTS ||--o{ ENVIRONMENTS : owns
    ENVIRONMENTS ||--o{ API_KEYS : issues
    ENVIRONMENTS ||--o{ ENDPOINTS : registers
    ENDPOINTS ||--o{ SUBSCRIPTIONS : matches
    ENVIRONMENTS ||--o{ EVENTS : stores
    EVENTS ||--o{ DELIVERIES : creates
    ENDPOINTS ||--o{ DELIVERIES : targets
    DELIVERIES ||--o{ DELIVERY_ATTEMPTS : records
    ORGANIZATIONS ||--o{ AUDIT_LOGS : tracks
```

Every record has a UUID and database-generated timezone-aware creation timestamp. Organizations, projects and environments have scoped slugs. Membership is unique by organization and user. API keys have globally unique public prefixes. Subscriptions enforce unique endpoint and event-type pairs. A delivery is unique per event and endpoint. Its composite foreign keys include `environment_id` on both paths, enforcing environment consistency even for direct SQL writes.

Events and audit metadata use JSONB. API keys store a keyed digest. Delivery rows capture their target URL at creation. New rows start at PENDING with zero attempts. Delivery attempt fields and reserved statuses support future lifecycle expansion. Event idempotency fields are reserved for future work and have no active deduplication contract.

History indexes lead with environment or organization, then timestamp and UUID. Most ownership links use restrictive foreign keys. Organizations, projects and endpoints can be deactivated. Keys are revoked in place. Member and subscription removal deletes the active configuration and retains its audit record. Establish retention periods and a reviewed purge process before public adoption. Future partitioning must account for PostgreSQL uniqueness requirements and composite foreign keys.
