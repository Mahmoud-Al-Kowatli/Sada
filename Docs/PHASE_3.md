# SADA banking software · Phase 3.0 through 3.4

The application remains a FastAPI modular monolith with SQLAlchemy 2 and a single transactional banking database. PostgreSQL 16 is the reference for concurrent work. SQLite supports local demos. The browser uses React, TypeScript and Vite.

This milestone stops before 3.5. Browser changes cover authentication, payment recovery, transfer details, filters and paging. The broader frontend architecture, dedicated beneficiary and statement screens, and persistent notification inbox remain later work. Model training and evaluation belong to the AI workspace.

## Verification on the local development machine

| Check | Result |
|---|---|
| Phase 2 baseline | 68 PostgreSQL tests, 66 SQLite tests with two PostgreSQL skips, six browser tests |
| Phase 3 PostgreSQL and Redis | 100 passed, zero skipped, 93% application statement coverage |
| Phase 3 SQLite | 93 passed, seven skipped, 92% application statement coverage. The other run exercises all seven external-service and concurrency tests |
| Frontend | TypeScript compilation, production Vite build and seven Playwright tests in Chrome passed |
| Quality | Locked dependencies checked, Ruff lint and format passed, strict mypy passed on the 71 configured source files |
| Docker Compose | Built API, worker and frontend. Started with PostgreSQL, Redis and an existing stub AI image in an isolated project. Tested login, CSRF, renewal, logout, payment retries, statement, PDF and reconciliation through the frontend proxy |
| Migrations | Fresh PostgreSQL and SQLite installations, legacy upgrades, schema drift checks, a disposable SQLite downgrade and re-upgrade, and two PostgreSQL backup restores passed |

FastAPI's TestClient emitted a Starlette deprecation warning about its HTTP client. These measurements cover local software behavior. Provider delivery, the trained detector, sustained load, independent security assessment and production infrastructure remain unverified.

### 3.0 and 3.1 · Regression protection and architecture

The OpenAPI regression fixture protects 39 previously documented method and path pairs and their response codes. The current schema exposes 64 operations at `/openapi.json`. The fixture does not establish field-by-field compatibility. Clients with pre-upgrade access tokens must sign in again because tokens now identify a server session.

- The architectural test checks domain imports, HTTP dependencies, explicit transaction ownership and writes in query modules. It complements the workflow tests.
- Domain policies cover money, posting validity, available funds, review eligibility, risk rules and business dates. Application commands coordinate writes. Read projections load histories, queue rows, assessments, audit actors and statement windows.
- A unit of work commits business changes and audit records together. Evidence cleanup follows transaction outcome. An injected audit failure left the OTP pending and removed the reservation, payment and ledger entries. A retry with the same key then succeeded.
- HTTP routers handle validation, permissions, transport and response formatting. Simple lookups and composition can stay in the router. The existing delivery worker, audit writer and external adapters remain shared infrastructure.

### 3.2 · Financial controls

All routes below use the `/api/v1` prefix.

| Operation | Contract |
|---|---|
| `POST /transfers/precheck` | Returns an OTP challenge and a warning for a similar held or completed payment in the previous five minutes |
| `POST /transfers` | Supply an `Idempotency-Key` of 8–128 letters, digits or characters from `._:-`. The browser uses the challenge identifier, separate from the OTP code |
| `GET /transfers/{transfer_id}` | Sender and recipient can see the latest status, explanation, posting and reversal identifiers |
| `GET /accounts/{account_id}/transfers` | Use limit, offset, inclusive start and end dates, and incoming or outgoing direction |
| `GET /accounts/{account_id}/statement` | JSON with opening, closing, running posted balances, count and opening basis. CSV and English PDF downloads use `format=csv` or `format=pdf` and require a period of at most 10,000 entries |
| `/beneficiaries` | GET and POST for saved destinations, PATCH and DELETE by beneficiary ID. Nicknames are private to each customer |
| `PUT /admin/accounts/{account_id}/freeze` | Requires a separate authorized actor, recent authentication, a boolean frozen state and a reason |
| `/admin/reconciliations` | POST to run, GET for history, GET by run ID for paginated issues |

Keys are scoped to the authenticated customer. A canonical fingerprint covers the source, destination, amount and note. Reusing the key with changed details returns HTTP 409. Matching retries return the original 200 or 202 response, even after a later reversal. Fetch the receipt to see current status. Older clients can omit the header and retain the single-use OTP behavior. They need a key for response replay. The browser preserves the key while retrying on the confirmation screen. After closing that screen, inspect history before initiating a new payment.

Two PostgreSQL tests submitted 20 simultaneous attempts each. One test produced one settled payment and one posting. The other produced one hold and one review case. Competing payments could not overdraw the account. Two reviewers competing for a case produced one claim and a repeated approval produced one settlement. Injected entry and frozen-balance discrepancies were detected without financial adjustment.

Statements follow posted money, including any existing frozen opening amount. Holds only reclassify available funds as frozen. The daily limit counts HELD and COMPLETED transfers by initiation date. The default business timezone is UTC. Set `SADA_BUSINESS_TIMEZONE` consistently on API and worker. Tests include a Riyadh date boundary and a daylight-saving transition.

#### Reconciliation operations

The worker checks the schedule once a minute. The default interval is 24 hours. Set `SADA_RECONCILIATION_HOURS=0` to disable scheduling. A PostgreSQL transaction lock prevents overlapping scheduled starts. Each run reads a consistent snapshot and stores a report. The one-shot command `python -m scripts.reconcile` exits with code 1 when discrepancies need review. It never repairs balances. The local synchronous demo needs the command or an explicit API run if no worker is running.

Checks cover entry balance, postings per transfer, reversal mirrors, holds, negative balances and the opening balance plus posted movements. The current implementation loads posting history into memory. Measure memory and worker delay with representative production volume before a larger deployment.

### 3.3 · Identity and permissions

- For browser login and registration send `X-Sada-Client: web`. The access and rotating refresh cookies are HttpOnly with SameSite Strict. Production adds Secure. The frontend removes the old localStorage token. Mutations require `X-CSRF-Token` from the readable session-bound CSRF cookie. Browser refresh is an empty POST to `/auth/refresh` with both headers. API clients use Bearer access tokens and pass their refresh token in a JSON body.
- Defaults are 15 minutes for access, seven days for a device session, and five minutes for recent authentication. Rotation never extends the absolute device lifetime. Reusing a consumed refresh token revokes the affected session.
- Use `GET /auth/sessions`, `DELETE /auth/sessions/{id}`, `POST /auth/logout` and `POST /auth/logout-all`. Password, TOTP and effective role changes invalidate existing sessions and pending transfer challenges.
- The profile supports optional TOTP enrollment, activation, deactivation and administrative reauthentication. Enrollment lasts ten minutes. A consumed authenticator step cannot be reused. Password reset and email verification challenges expire after 15 minutes and are single use. Reset still requires TOTP for enabled accounts.
- `GET /admin/permissions` and `GET /admin/security-events` require `security.view`. Server checks read current grants. Sensitive settings, role changes, reversals and freezes require recent confirmation. Transfer participants cannot approve or reverse their own payments.
- Production requires separate JWT, evidence and TOTP secrets of at least 32 characters, PostgreSQL, Redis, disabled debug and disabled OTP echo. Preserve prior evidence keys and migrate encrypted files before switching keys. SQL parameter values are hidden from engine errors. API request logs use route templates and omit bodies, raw URLs and headers.
- Configure `SADA_DELIVERY_URL` and `SADA_DELIVERY_TOKEN` for an HTTPS gateway accepting an authenticated JSON POST with channel, recipient, template and code. Success is a 2xx response. SMS requires a recorded phone number. Development email stays in memory when no gateway is configured. No public endpoint exposes the mailbox. The delivery contract was tested locally with simulated success and failure. No live SMS or email was sent.

### 3.4 · Migration and query performance

| Revision | Purpose |
|---|---|
| 0005 | Opening balances, retry records, beneficiaries, reconciliation reports, one original posting per transfer, one review per subject and lookup indexes |
| 0006 | Device sessions, refresh history, verification challenges, credentials, permissions, role grants and security events |
| 0007 | Ordered indexes for unfiltered review cases and submitted tickets |

Before upgrading a persistent instance, stop writes, preserve the database, evidence directory and keys, and restore the backup to an isolated database. Check for duplicate postings or review subjects before creating unique indexes. Investigate conflicts individually. No migration deletes conflicting financial rows. Run `alembic upgrade head`, `alembic check` and reconciliation against the restored copy first. To recover from a failed deployment, restore the verified pre-upgrade backup with matching application version, keys and evidence. Downgrading the schema drops new operational data and is suitable only for disposable tests.

**Legacy balances require independent review.** The migration derives opening totals by subtracting posted net movements and derives initial frozen amounts by subtracting active holds. Both retain an INFERRED basis. Verify against independent records before accepting historical balances. The restored 0004 fixture kept all three account IDs, account numbers, available amounts and frozen amounts. All three produced VERIFY_OPENING flags. The separate 0007 restore matched all three accounts, four ledger entries, two payments and two replay records and reconciled with zero issues.

PostgreSQL uses a pool of 10 connections per process, up to 15 overflow connections, a 15-second checkout timeout, connection checks and a 30-minute recycle interval. Size each process against the database connection budget. The API supports bounded list queries with limit and offset. Case, support and audit projections each use one SQL statement per page, excluding authentication. The tests count those statements.

| Local PostgreSQL EXPLAIN ANALYZE, first 50 rows | Before paging IDs ahead of joins | After |
|---|---:|---:|
| Combined incoming and outgoing transfer history | 20.646 ms | 0.419 ms |
| Unfiltered review queue | 42.418 ms | 1.136 ms |

The disposable fixture contained 20,000 held transfers from one source and 20,000 associated open cases. The query plans used ordered scans after the changes. Measurements exclude API overhead and the separate ownership lookup, and reflect individual executions on this machine. The fixture transaction was rolled back.

## Repeat the checks

From `backend` with Python 3.12 and uv, run the following commands.

```sh
uv sync --locked
uv run --locked ruff check
uv run --locked ruff format --check
uv run --locked mypy
uv run --locked pytest -q --cov=app
```

Repeat pytest with `SADA_TEST_POSTGRES_URL` and `SADA_TEST_REDIS_URL` pointing at dedicated test services. PostgreSQL fixtures use a disposable schema. The migration regression uses a temporary SQLite file. From `frontend`, run `npm ci`, `npm run build` and `npm run test:e2e`. The browser harness starts an isolated API and Vite server and uses Chrome on Windows or Playwright Chromium on Linux. The workflow in `.github/workflows/verify.yml` provisions PostgreSQL and Redis for CI.
