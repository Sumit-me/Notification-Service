Notification Service — Design Document

High-level architecture
-----------------------

Client -> FastAPI API -> Postgres (persist) + Redis (priority queue)
                         |
                         v
                      Worker(s) -> Mock Providers

- The API validates and persists notification requests, then enqueues per-channel delivery jobs into Redis (sorted set). Workers pop ready jobs, call provider adapters (mocked), and record attempts to Postgres.

Database schema (key tables)
----------------------------

1. `user_preferences`
   - `user_id` (PK string)
   - `email_opt_in` (bool)
   - `sms_opt_in` (bool)
   - `push_opt_in` (bool)
   - `updated_at` (timestamp)

2. `notifications`
   - `id` (uuid PK)
   - `user_id` (string)
   - `channels` (json) — list of channels requested/allowed
   - `template` (text)
   - `payload` (json)
   - `rendered_message` (text)
   - `priority` (enum)
   - `status` (enum: pending/sent/delivered/failed)
   - `idempotency_key` (nullable unique)
   - `attempt_count` (int)
   - `last_error` (text)
   - `created_at`, `updated_at`

3. `notification_attempts`
   - `id` (serial PK)
   - `notification_id` (FK -> notifications.id)
   - `channel` (enum)
   - `attempt_number` (int)
   - `status` (enum)
   - `error_message` (text)
   - `created_at`

Failures and retry strategy
---------------------------

- Each delivery attempt (per channel) is persisted in `notification_attempts` so failures are auditable.
- On transient errors the worker re-enqueues the job with a delay by assigning a future score in the Redis sorted-set. Exponential backoff delays used in this implementation: 1s, 2s, 4s (max 3 retries).
- After exceeding retries the attempt is marked `failed` and the parent notification's status is updated.

Scaling considerations
----------------------

- Workers are stateless and can be scaled horizontally; they all share the same Redis queue and Postgres database.
- For higher throughput (1000+ notif/s) the following approaches are applicable:
  - Increase worker count and use a worker pool with concurrency.
  - Shard processing by channel, priority, or user ranges to distribute load across multiple Redis instances.
  - Use a more scalable queue (Kafka, RabbitMQ) for extremely high durability and throughput requirements.
  - Implement batching to reduce outbound provider calls.

Trade-offs and rationale
-----------------------

- Redis sorted-set as priority queue: simple, persistent across restarts, and supports priority ordering via score. For production, a message broker like Kafka would provide stronger durability and consumer groups.
- Mocked providers: simplifies the assignment scope and focuses on service architecture. Real providers require credentials, rate limits, and error semantics which add complexity.
- Delivered state: this demo records `sent` and `failed`; moving to `delivered` would require webhooks or polling from providers, which is out of scope.

Summary
-------
The design emphasizes separation of concerns (API, durable storage, queueing, workers) and supports horizontal scaling. The implementation covers the core assignment requirements: multi-channel delivery, preferences, priority, retries, idempotency, rate-limiting, and delivery tracking.
