# SADA software review

This is the Phase 2 baseline. See the [current banking and identity verification report](PHASE_3.md) for Phase 3.0 through 3.4.

## Scope

This review covers the Arabic React application, FastAPI banking API, PostgreSQL, Redis worker, local demo and integration points for audio assessment. The AI workspace owns model training, preprocessing, checkpoints, evaluation data and explanations. The software can display real reports once supplied. No measured detector accuracy is implied by the UI tests.

## Run locally

Run `docker compose up --build` from the project root. Open [the application](http://localhost:5173/login). The [README](../README.md) has demonstration users and port overrides. Docker Compose runs the API, worker, Redis, PostgreSQL, AI service in stub mode and Vite. It binds host ports to loopback. A fresh demo creates a simulated opening balance for each seeded account. The preexisting 5,000 SAR frozen opening balance in Ahmad's fixture is independent of subsequent transfer holds.

On Windows, `start-dev.bat` uses local SQLite and synchronous assessments. It applies Alembic migrations before seeding. Use Docker Compose for PostgreSQL row locking, background retries, expiry cleanup and webhook delivery. Back up non-disposable data before upgrades. The local demo includes credentials, simulated balances and echoed OTPs.

## Customer and staff workflows

- Register or sign in as a customer. Profile changes require the existing password and revoke older sessions when saved. Changing a contact number routes to a voice-confirmed support request.
- Enter the destination account and amount for a transfer. An OTP is bound to both accounts and amount and locks after five invalid attempts. A wrong OTP keeps the customer signed in. Recheck available balance, currency and the daily total under ordered row locks on PostgreSQL. Risk rules can hold a payment for review. A reversal adds opposite ledger entries, updates transfer history and cannot itself be reversed.
- File a support request with `consent=true`, an account ID, description, audio file, request type and the matching value below. These are new requirements for direct API clients. Existing incomplete tickets can be inspected or rejected. Submit a new structured request to authorize changes.
- Microphone recordings use 10–60 seconds of mono 16-bit PCM at 16 kHz. Uploaded files use WAV or FLAC up to 10 MB with a declared duration of 3–60 seconds. The backend checks the header. The AI process performs decoding and quality checks. Playback requires a staff session and is audited. Expired evidence is unavailable even if the worker is offline. Decisions schedule file removal after commit. Deletion failures require operator attention.
- Staff see ordinary submissions alongside risk cases. Claim the request, check the requested value, evidence and risk context, then record a reason. A reviewer cannot decide their own case. Approval applies the change and writes the audit event atomically. A separate transfer reviewer retains their claim. Rejecting a support ticket leaves the original held transfer available for review.
- Customers see a polling status list for their tickets and latest 50 transfers. The list reflects current status and has no separate unread or delivery history. Mobile navigation and tables scroll within the page.
- System administrators can change validated risk settings and roles, inspect the audit log, reverse ledger transactions, review webhook receipts and download model metrics. Role changes invalidate affected sessions.

| Request | Form field | Approval effect |
| --- | --- | --- |
| RAISE_LIMIT | requested_limit | Rechecks and raises the daily transfer limit |
| UPDATE_CONTACT | requested_phone | Updates the contact number shown in the profile |
| RELEASE_HELD | related_transfer_id | Checks ownership, settles the held amount and closes its transfer case |

## Integration contracts

- `SADA_QUEUE_ASSESSMENTS=true` creates a PENDING assessment and a durable job in the ticket transaction. The client polls while the ticket is ASSESSING. Run `python -m scripts.worker` with the same PostgreSQL, Redis, AI URL, evidence directory and key as the API. Only UUIDs enter Redis. The worker refills missing work from PostgreSQL and locks each job. A crash can repeat an external request. The local assessment and case are written once. An unavailable service gets three retries with backoff, followed by ordinary non-AI risk rules.
- `SADA_WEBHOOK_URL` and `SADA_WEBHOOK_SECRET` enable signed delivery of `case.opened`, `case.decided` and `transfer.held`. The JSON body contains event_id, kind and subject_id. X-Sada-Signature is a hex HMAC-SHA256 of the raw body. Receivers must deduplicate by event_id. Compose sends to a local simulator. It rejects tampering and is disabled in production. Failed jobs remain in the delivery table after three retries.
- `SADA_MODEL_REPORTS_DIR` points to read-only JSON reports. Each has model_version and a conditions list. Each condition supplies condition, eer, auc and confusion_matrix ordered [[TN, FP], [FN, TP]]. Rates range from 0 to 1. An empty directory shows no scores. The API skips malformed reports. The case screen can request a PNG using the AI assessment UUID, subject to retention and staff permissions. The AI service must implement the heatmap endpoint before real images are available.
- `SADA_EVIDENCE_KEY` sets a separate encryption secret. Existing installations default to the original JWT-derived key. Changing keys without migrating retained files makes those files unreadable.
- For a local support call, sign in from two browser profiles on localhost or HTTPS. A customer consents and calls. A reviewer answers. WebRTC carries audio directly between peers. The customer's browser sends separate four-second PCM windows to the API. The staff indicator follows the configured thresholds, with an unavailable state on failure. Single-process signaling is ephemeral. A production relay, shared signaling, server-side track capture and cross-network testing are still required for the original LiveKit or mediasoup design. Treat browser-submitted audio as untrusted.

## Verification

| Local check | Result |
| --- | --- |
| PostgreSQL 16 | 68 passed, including concurrent OTP replay and daily-limit contention |
| SQLite | 66 passed, two PostgreSQL-specific tests skipped, 92% backend statement coverage |
| Chrome with Playwright | Six scenarios passed, including mobile layouts, microphone denial, a connected two-browser call during an AI outage, account registration and password rotation |
| Static checks and build | Ruff, scoped mypy and the TypeScript/Vite production build passed |
| Migrations | Alembic found no schema drift on either database. A disposable SQLite migration from revision 0001 to 0004 retained the demo balances |
| Compose | The worker was killed during inference, restarted, and completed one local assessment and one review case. The simulator received all three signed event types |

The backend test client reports a Starlette deprecation warning for httpx. These results were obtained locally. Hosted CI and a production environment were not exercised.

From backend run `uv sync --locked`, `uv run --locked ruff check`, `uv run --locked ruff format --check`, `uv run --locked mypy` and `uv run --locked pytest -q --cov=app`. Mypy covers the configured application modules, core, bootstrap and shared code. Repeat the suite with the [PostgreSQL test settings](PHASE_2.md) against an isolated instance. Run `alembic upgrade head` and `alembic check` on the test database.

From frontend run `npm ci`, `npm run build` and `npm run test:e2e`. Tests use installed Chrome on Windows or Playwright Chromium on Linux. Install Chromium with `npx playwright install --with-deps chromium` on Linux. The suite starts a temporary SQLite API and Vite on ports 58062 and 55162. It uses synthetic microphone input and fixture metrics. The worker restart and signed delivery checks also ran against an isolated Compose stack with the AI stub.

## Release boundary

Use this version for development and demonstrations. Real SMS, model accuracy, Grad-CAM output, recovery of failed deliveries, reconciliation, network load and independent operational and security reviews remain open. The optional later features in [the roadmap](ROADMAP.md) are outside this software review. No remote deployment or production database migration is part of this work.
