# Phase 3.5 verification report

Phase 3.5 reorganizes the banking frontend and makes its API contract and regression tests repeatable. It keeps React 18, React Router 6, Vite 5 and FastAPI. It introduces no database migration. The accounting rules, risk decisions and model-training pipeline are outside the change.

## Delivered

- Replaced the shared page directory with lazy-loaded features for customer banking, staff review, administration, security, support and live calls. Shared controls handle fields, monetary input, pagination, loading, errors, confirmations and connection status.
- Defined FastAPI response models for previously untyped responses and described held payments and binary downloads. Regeneration checks 64 documented API operations against the committed TypeScript contract.
- Added in-memory TanStack Query reads with cancellation, invalidation and conditional polling. Account data is cleared on session change. Session renewal and failed financial writes have separate recovery paths.
- Added React Hook Form and Zod validation, exact decimal calculations, numeric normalization and six-digit OTP input. Duplicate submission is guarded synchronously. Lost payment responses preserve the challenge ID for a deliberate retry.
- Added Arabic and English presentation, permission-aware navigation and controls, keyboard-accessible Radix confirmations, session recovery, and draft warnings on transfers and support tickets.
- Added [frontend architecture](FRONTEND_ARCHITECTURE.md), [verification instructions](FRONTEND_TESTING.md) and the automated checks in [verify.yml](../.github/workflows/verify.yml).

## Local verification

| Check | Result |
| --- | --- |
| FastAPI contract | 64 operations matched |
| Backend lint, format and mypy | Passed |
| SQLite | 93 passed, 7 service-specific tests skipped |
| PostgreSQL 16 and Redis 7 | 100 passed including the service-specific tests |
| Fresh Alembic upgrade and schema comparison | Passed with no pending migration operations |
| Windows frontend checks | Strict type checking, ESLint, Prettier, 43 Vitest tests and production build passed |
| Linux Node 22 container | Clean lockfile install, type checking, ESLint, Prettier, 43 Vitest tests and production build passed |
| Playwright | 15 passed across 13 Chrome tests and the compatibility scenario on Firefox and WebKit |
| Docker Compose | Six test services started. Browser login, account lookup, OTP transfer, history and logout passed |
| Production preview | English login, route loading, cancel and confirm draft navigation, and logout passed against the Docker API |

The seven original scenarios remain covered. New checks caught a delayed OTP focus race, an incorrect unauthorized redirect and two submissions in the same event turn. The corrected flow sends one payment request for two synchronous clicks. The separate lost-reply test verifies that a customer retry sends the same key, receives the same reference and produces one visible transaction. A competing reviewer cannot claim a second time. Rejecting the held payment restores the available balance.

## Coverage

| Metric | Gate | Windows | Linux Node 22 |
| --- | ---: | ---: | ---: |
| Application statements | 85% | 92.41% | 92.30% |
| Authentication feature statements | 95% | 96.17% | 96.17% |
| Session provider statements | 95% | 100% | 99.16% |
| HTTP client statements | 95% | 99.08% | 99.08% |
| Transfer feature statements | 95% | 98.88% | 98.88% |
| Financial, digit and validation utility branches | 100% | 100% | 100% |

Overall application branch coverage was 80.94% on Windows and 80.76% with Node 22 on Linux. Coverage is measured with Vitest and V8. Browser runs are counted separately.

## Performance and accessibility

The original single JS bundle measured 236.77 kB before compression and 75.40 kB gzip. The new entry chunk measures 366.90 kB and 116.57 kB gzip. A cold production login fetched six JavaScript chunks totaling approximately 145.47 kB when individually gzipped. The larger initial download is a tradeoff of the new router, query, localization and validation dependencies. Authentication validators were separated so that the 13.33 kB gzipped decimal chunk loads after login when needed. The production smoke test verified that login skips the money, administration, review and calls chunks. The stylesheet grew from 2.34 to 2.77 kB gzip.

The compatibility test checks the dashboard in both reading directions at eight viewport widths. Chromium axe checks covered login, both dashboard languages and the transfer form. Keyboard checks cover language selection and dialog cancellation. Screenshots were inspected at 375 and 1440 pixels. The tests cover representative flows and do not establish full WCAG conformance or physical device compatibility.

## Boundaries and follow-up

The Docker run used a separate Compose project, disposable data and an existing AI test image. Browser regression tests simulate unavailable scoring and local delivery. No trained-model accuracy claim, external email delivery test or production deployment is included. The local backend suite emitted a Starlette TestClient deprecation warning about httpx. The frontend toolchain also reports dependency deprecations during installation. The Node 22 verification used the committed lockfile. GitHub-hosted CI has to run after publication.

Phase 3.6 has not started. Keep the Phase 3.2 idempotency contract intact and monitor cold-login download size in future changes.
