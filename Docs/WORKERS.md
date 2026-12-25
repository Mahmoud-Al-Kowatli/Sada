# Worker recovery and administration

Revision 0009 adds delivery failure codes, retry cycles, timestamps, worker heartbeats and the jobs.manage grant for system administrators. The outbox row and its original event ID remain the durable source. A worker reads a Redis set of opaque IDs, periodically refills it from due work and directly queries the database on a Redis exception. Redis stores neither media nor webhook content. Production authentication still needs Redis for rate limits.

Run `uv run --locked python -m scripts.worker` with the same database, evidence directory, encryption keys, AI URL, Redis URL and webhook settings as the API. Multiple workers use PostgreSQL row locks and SKIP LOCKED. A stop signal lets the current iteration finish. Lost Redis hints and interrupted transactions are recoverable from due rows. Outbound HTTP delivery is at least once. The receiving institution must deduplicate the original event ID if a worker dies between receipt and local commit.

## Recover a failed job

1. Open Administration → Background jobs. Check the worker heartbeat, queue mode, pending count, number of attempts and failure code. A heartbeat older than 60 seconds is stale. Heartbeats are refreshed roughly every ten seconds. Obsolete rows age out after a day while a worker is running.
2. Check the provider, evidence availability, URL or credentials appropriate to the failure. Webhooks retry after 2, 4 and 8 seconds. An exception in the handler rolls back the handler savepoint and records a sanitized code. An unavailable AI result after the assessment retry budget is handled as unavailable under the existing review policy.
3. A terminal failure sends an operations notice. An administrator with jobs.manage and recent authentication can confirm retry in the UI. Reauthentication requires fresh confirmation. POST /api/v1/admin/jobs/{event_id}/retry locks the row, accepts FAILED only, records RETRY_DELIVERY and schedules a fresh cycle. Concurrent requests conflict. The command cannot rerun a transfer, reverse a posting or edit the delivery payload.
4. Check the new status in GET /api/v1/admin/jobs and verify the receiver's receipt by ID. Repeated failure in a new retry cycle generates a new alert. Investigate persistent failures before further retries.

The administration view polls every ten seconds. Read the audit trail when investigating a manual requeue. The health page is observational. Worker start and stop remain explicit deployment operations.
