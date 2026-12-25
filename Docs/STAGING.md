# Isolated deployment rehearsal

Run from the repository root with Docker Compose and the backend Python 3.12 environment. Commands below assume the environment has been activated. Install the backend first with uv sync --locked from backend. The rehearsal uses its own Compose project named sada-local-stage. It must run on a local Docker engine with loopback publishing. It does not use any existing customer servers.

```sh
python ops/stage.py up
python ops/stage.py smoke
# With frontend dependencies and Chromium installed
node frontend/scripts/stage.mjs
python ops/load_check.py
python ops/stage.py rehearse
python ops/stage.py down
```

## Components and boundaries

The standalone docker-compose.stage.yml serves a Vite production build through Nginx at https://127.0.0.1:58443. Only the proxy publishes a port. All containers share a private project network. Backend and worker share the encrypted evidence volume. The API applies Alembic upgrades and starts with production settings. Demo seeding, debug output and OTP echoes are disabled. Registration creates a zero-balance customer. Secure cookies, CSRF and dependency readiness are tested. The built-in delivery simulator is disabled. Real email and SMS, an external scorer and external media servers are intentionally unconfigured here. The ordinary demo Compose stack is separate.

The stage initializer creates a 30-day localhost certificate, a private key, a Fernet backup key and independent service secrets under ignored var/stage. The smoke client trusts that local certificate specifically. Do not commit or share this directory. The development certificate does not establish a public trust chain. Stopping the stage preserves its data and credentials. Keep service secrets with the matching deployment. Rotating the evidence or MFA key requires a migration. In a real deployment, keep a separate secured copy of the backup key, evidence key and MFA key. Use externally managed TLS, least-privilege service identities, protected networking and a secret manager.

## Monitoring

GET /health reports process liveness. GET /ready checks PostgreSQL and, when rate limiting requires it, Redis. The production API fails closed when limits cannot be checked. The queue worker can continue polling PostgreSQL during a Redis outage. Live messages degrade to polling. Unavailable scoring leaves the human review policy active.

GET /api/v1/admin/metrics requires a valid session with security.view. The endpoint exports Prometheus text with response counts grouped by HTTP status class and cumulative duration to response headers. HTTP counters are per API process and reset when it restarts. Delivery backlog, worst overdue time, active workers and last reconciliation come from PostgreSQL. A discrepancy gauge of -1 and timestamp 0 mean there has been no reconciliation. See [sample alert rules](../ops/alerts.yml). A deployment must configure a protected scraper with rotating credentials, route the alerts and exercise the paging path. These samples do not activate an external monitoring service.

Investigate missing workers or lag using the [worker runbook](WORKERS.md). For a ledger discrepancy preserve the audit trail and run an authorized reconciliation. Never edit historical postings. An approved correction should use the reversal workflow. Logs use request IDs and route templates. Keep infrastructure logs protected and avoid collecting credentials, request bodies or audio.

## Backup and recovery

Run `python ops/stage.py backup` to create a time-consistent, encrypted archive for the local rehearsal. This stops only this project's worker and API during capture. It restarts them in a finally block. Plan for that downtime and verify readiness afterwards. PostgreSQL is exported in custom format. Encrypted evidence copies are bundled with verification data. Redis can be rebuilt from durable state. The example is memory bound and explicitly rejects payloads over 128 MiB. Production needs a streaming backup process, defined retention, off-host storage and independent key custody.

By default rehearse creates a new snapshot. To verify an existing one, run `python ops/stage.py rehearse --snapshot var/stage/snapshot-ID.enc`. The script authenticates the archive, restores it inside a fresh network-isolated PostgreSQL container, checks schema revision, account balances, signed ledger totals, selected row counts and decryptability of evidence files. It stops the disposable destination and never overwrites the source. This check is not a full application failover. A production recovery would additionally revoke restored sessions, review outbound delivery replay with the institution, verify reconciliation and conduct a controlled cutover.

For a release, first rehearse migrations and restore on a copy, capture a verified snapshot, deploy compatible API and worker builds, verify health, access controls and balance reconciliation, and then switch web traffic. If verification fails, stop writes and restore into a new isolated destination. Never downgrade a live inbox or job table just to roll back application code.

## Read workload

The load check creates eight isolated customer accounts and makes 30 authenticated reads per account. It verifies account IDs and statement ownership, then logs each customer out. Run on disposable data only. If both smoke checks ran recently, wait one minute before the workload to avoid registration throttling. Repeated runs within a minute can hit the intentional ten-registration rate limit. The workload does not model maximum throughput, sustained production traffic, financial posting capacity or external service latency.
