# Phase 3 software verification

**Decision.** The local banking and support workflows are ready for a supervised demonstration using synthetic accounts. Public banking use remains gated by the external tests and operational controls below. This report covers the software work through 3.10. The AI research track has its own owner and evidence requirements.

## Changes since 3.5

| Phase | User or operator outcome | Implementation record |
| --- | --- | --- |
| 3.6 | Customers can manage beneficiaries, start transfers from saved recipients, open receipts, export bilingual statements and read a persistent inbox across sessions. | [Workflow checks](PHASE_3_6.md), [balances and exports](STATEMENTS.md), [delivery rules](NOTIFICATIONS.md) |
| 3.7 | Administrators see queue health, identify failures and retry a delivery with reauthentication and an audit entry. A retry preserves the event ID and cannot post money twice. | [Worker recovery](WORKERS.md) |
| 3.8 | After consent, a customer and an agent can use a shared LiveKit room. A server monitor collects four-second windows from the customer track. Missing or stale scores appear unavailable. | [Media setup](MEDIA.md) |
| 3.9 | Operators can check dependencies and restricted metrics, rehearse HTTPS deployment, create an encrypted snapshot and verify recovery in a separate database. | [Deployment and recovery](STAGING.md), [alert rules](../ops/alerts.yml) |
| 3.10 | Repeatable browser tests, a small authenticated workload, migration checks and recovery tests exercise the combined system. | [Test commands](FRONTEND_TESTING.md), [workflow](../.github/workflows/verify.yml) |

The API remains a FastAPI modular monolith. Commands own transaction boundaries. Statement, inbox and operations queries use projections over the same durable database. PostgreSQL coordinates concurrent updates and holds durable delivery state. Redis accelerates dispatch and inbox updates. Production rate limits require Redis. The default development setup keeps direct peer calling. Shared rooms require explicit configuration and a supervisor.

## Local test results

| Check | Result |
| --- | --- |
| PostgreSQL 16 with Redis 7 | 119 passed. Application coverage was 3,734 of 3,901 statements (95.72%). |
| SQLite | 107 passed and 12 service-specific cases skipped. The service-backed run covers these cases. |
| Migrations | Alembic upgraded to 0010. Schema comparison found no pending changes. |
| Static checks | Ruff checks and formatting, mypy on 89 sources, TypeScript, ESLint and Prettier passed. |
| API contract | 81 operations matched the generated TypeScript contract. |
| Frontend | 53 tests passed. Windows statement coverage reached 93.41% overall, 99.61% for notifications, 98.99% for transfers and 96.17% for authentication. The Linux Node 22 run measured 93.33% overall. |
| Browser suite | All 18 scenarios passed. Chromium runs the banking, security, inbox and compatibility flows. Firefox and WebKit repeat the compatibility flow. |
| Shared media | One additional Chromium integration passed with two simulated microphones and a local LiveKit server. |
| Production build | The Vite build and the Nginx HTTPS smoke tests passed, including a 375-pixel browser, locally served Cairo, a live stream, read state, Arabic PDF and logout. |

The worker exercise stopped Redis and confirmed database dispatch. It also stopped the worker with pending work, restarted it and verified delivery. Concurrent retry requests for one failed item yielded one accepted retry and nine conflicts. Receivers must deduplicate event IDs because external delivery is at least once.

The shared media test observed live audio tracks on both sides and a server assessment attempt while the scorer was offline. No browser sample upload was made. Hanging up ended the remote call. Separate adapter tests supplied low, medium, high and unavailable scores. The PostgreSQL suite also checks competing agent claims and subscription renewal during a heartbeat lock.

The isolated HTTPS stack used synthetic data, production cookie settings and a locally trusted test certificate. The Python check verified certificate trust, readiness, secure cookies, CSRF enforcement, authorization and logout. The browser checked the built site for console errors. The recovery rehearsal compared database revision, balances, ledger totals and row counts, and decrypted one synthetic evidence file. The source remained available after restart. The restore destination had no external network access.

## Read workload

Each run registered eight temporary customers and made 30 authenticated reads per customer against the HTTPS stack. The routes covered accounts, statements, transfers, beneficiaries, inbox and unread count. Durations below are milliseconds per read. Total elapsed time includes registration and logout.

| Run | Successful reads | Errors | Median | p95 | p99 | Maximum | Elapsed |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| First | 240 | 0 | 61.26 | 79.64 | 111.38 | 116.04 | 2.70 s |
| Repeat | 240 | 0 | 58.12 | 98.16 | 140.21 | 142.33 | 2.35 s |

These are small local read workloads with fresh accounts. A production capacity estimate needs realistic ledger sizes, concurrent writes, long-running streams, external services, media traffic and a sustained test against an agreed target.

## Release checks still required

1. Run hosted CI on the reviewed branch. Local runs exercised the commands independently. No GitHub run was triggered here.
2. Validate real SMS and email delivery, institution webhook deduplication, deployed model responses, score quality and any real explanation images. Model training and acceptance are separate.
3. Exercise WSS and TURN on restrictive networks with physical devices, multiple API instances, media failover and actual callers. The loopback test logged some unsuccessful network candidate probes but completed the audio path.
4. Configure production secret custody, certificates, backups, alert routing, retention and recovery targets. Exercise failover and independent security and accessibility review before live use. The local backup pauses writes and supports small archives only.
5. Track the Starlette test client deprecation warning and the Vite size warning. The initial JavaScript entry measured 121.87 kB compressed. The LiveKit chunk measured 620.77 kB before compression and 164.97 kB compressed. It loads when joining a shared call.

Earlier records cover [Phase 2](PHASE_2.md), [3.0–3.4](PHASE_3.md) and [3.5](PHASE_3_5.md). Future product decisions are listed in the [roadmap](ROADMAP.md).
