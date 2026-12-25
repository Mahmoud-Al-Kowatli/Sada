# Backend foundation

Sada remains a FastAPI modular monolith with one transactional banking database. The audio service is a separate process. Phase 2 applies domain-driven design to risk scoring and separates commands from queries for transfers. Existing services still handle other workflows. There is no event bus, replicated read store or event sourcing.

## Where to change behavior

| Concern | Starting point under `backend/app/` |
|---|---|
| Service startup, routers and shutdown | `bootstrap.create_app` and `main.app` |
| Configuration | `core/config.py` reads `SADA_*` once per process |
| HTTP errors and safe request metadata | `core/exceptions.py` and `core/middleware.py` |
| Risk weights and business thresholds | `modules/risk/domain/policies.py` |
| Risk configuration and history lookups | `modules/risk/infrastructure/facts.py` |
| Combining facts with policies | `modules/risk/application/evaluate.py` |
| OTP issuance and transfer execution | `modules/transfers/application/commands.py` |
| Account history projection | `modules/transfers/application/queries.py` |
| Transfer and ledger persistence | `services/transfers.py` and `services/ledger.py` |
| Currency and precision | `shared/domain/money.py` |
| Database commit and rollback | `shared/infrastructure/unit_of_work.py` |

Risk policies depend on ordinary Python values. The SQLAlchemy adapter supplies the policy settings and facts. Scores use integer tenths internally. Five points mean 0.5 and trigger review. Prior beneficiaries count only completed transfers. Recent activity includes all recorded transfer statuses. Open support cases exclude transfer cases. Invalid or unavailable audio adds zero points.

The transfer command owns the request session transaction, including OTP verification and posting or holding funds. A failed posting rolls back OTP use, account changes, ledger and audit rows. An expired OTP is deliberately recorded before returning the existing 401 response. A case decision uses the same transaction pattern. Nested transaction owners are rejected. Services may flush but must leave commits to the owner. Filesystem effects such as evidence deletion are outside SQL transaction guarantees.

History reads verify ownership, then project up to 50 incoming and outgoing transfers from the same database. Settings queries return defaults without creating records. The seed job persists missing settings explicitly. Audio retrieval is an audited operation even though it uses GET.

## Reproduce local checks

Use Python 3.12 and uv. The Windows launcher bootstraps uv under `.dev-tools` if necessary. Run `.\start-dev.ps1 -PrepareOnly` to prepare the application environments without seeding or opening windows. The commands below assume uv is on PATH.

```powershell
Set-Location backend
uv sync --locked
uv run --locked ruff check
uv run --locked ruff format --check
uv run --locked mypy
uv run --locked pytest -q --cov=app
```

The backend lock is authoritative. Regenerate the compatibility export after deliberate dependency changes with `uv export --locked --no-hashes --no-emit-project --no-dev --no-header --no-annotate --output-file requirements.txt`. Strict mypy currently covers the core, factory, shared code and migrated modules. Ruff also checks the legacy backend and tests.

For PostgreSQL, use a disposable test database with permission to create schemas. The workflow suite creates a unique schema, restricts its search path to that schema and removes it at teardown. Alembic runs separately on the database named by `SADA_DATABASE_URL`. Never point the test setup at production.

```powershell
$env:SADA_TEST_POSTGRES_URL = 'postgresql+psycopg://sada:sada@127.0.0.1:55439/sada_test'
$env:SADA_DATABASE_URL = $env:SADA_TEST_POSTGRES_URL
uv run --locked alembic upgrade head
uv run --locked alembic check
uv run --locked pytest -q
Remove-Item Env:SADA_TEST_POSTGRES_URL, Env:SADA_DATABASE_URL
```

The initial schema creates the audit ID as a primary key. PostgreSQL merged the previous redundant uniqueness declaration into that key under the name `uq_audit_id`. The ORM now names the primary key explicitly. No data migration is needed.

## Running the stack

In the repository root, use `docker compose up --build`. All published ports bind to loopback. Override host ports with `SADA_POSTGRES_PORT`, `SADA_REDIS_PORT`, `SADA_BACKEND_PORT`, `SADA_AI_PORT` or `SADA_FRONTEND_PORT`. The container network uses the original service ports. If another project already uses 5432 or 6379, set the first two variables to free ports before starting Compose.

`GET /health` checks the API process. `GET /ready` runs a database query and returns 503 on connectivity errors. The optional AI service does not block readiness. The latter endpoint is excluded from OpenAPI to preserve the existing contract. Responses include an X-Request-ID. The request logger emits route templates, status, duration and request identifiers. Disable default Uvicorn access logs with `--no-access-log` to avoid logging raw request URLs.

The supplied Compose file and Windows launcher are for local demos. Production configuration rejects debug mode, OTP echo, example signing secrets and the demo database configuration. The demonstration seed exits in production. These checks alone do not make Sada suitable for real banking. OTP delivery remains simulated, the classifier remains a stub, and financial concurrency and reconciliation work are deferred.

## Local verification at the Phase 2 handoff

This is the historical baseline. The subsequent [software review](SOFTWARE_REVIEW.md) covers the extended API, new migrations, browser automation, concurrent payment tests and worker recovery.

The original checkout at `4a33524` passed 15 backend and 5 AI tests. The revised backend passed 48 tests on SQLite and the same 48 on PostgreSQL 16. SQLite coverage measured 93% of backend statements. All 5 AI tests passed locally and in Docker. The generated banking OpenAPI schema matched all 25 baseline operations. Ruff, scoped mypy, Alembic migration and schema comparison, and the frontend build passed.

Live HTTP checks through the Vite proxy used isolated demo databases on Windows and Docker. Both exercised customer and reviewer login, a completed transfer, a held transfer, rejection, history, balance restoration and a WAV ticket through the actual AI process in stub mode. Stopping the AI container yielded a successful ticket response with an unavailable assessment. These checks did not measure model accuracy, automate browser interactions or test concurrent financial operations. The GitHub Actions workflow has only been checked locally. Dependency warnings remain for the HTTP test client and the AI startup hook.
