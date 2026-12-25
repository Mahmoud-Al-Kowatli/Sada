# Frontend verification

Run these commands from the repository root with Python 3.12, uv and Node.js 22.12 or later in the Node 22 line. The frontend workflow uses Node 22. On Windows the Chromium project uses installed Google Chrome. On Linux, install browser system dependencies with Playwright's `--with-deps` option.

```sh
cd backend
uv sync --locked
cd ../frontend
npm ci
npx playwright install chromium firefox webkit
npm run verify
```

The API contract commands use the backend virtual environment. `SADA_PYTHON` can specify another interpreter containing the same dependencies. Use an absolute path or one relative to the backend directory.

## Checks

| Command from frontend | Checked behavior |
| --- | --- |
| `npm run api:check` | Compare the committed TypeScript contract against FastAPI |
| `npm run typecheck` | Strict TypeScript compilation |
| `npm run lint` | ESLint, hook dependencies, import boundaries and zero warnings |
| `npm run format:check` | Prettier consistency, excluding generated outputs |
| `npm test` | Vitest, jsdom, React Testing Library and MSW |
| `npm run test:coverage` | V8 statement and branch coverage, HTML report in frontend/coverage |
| `npm run build` | TypeScript and production Vite build with chunk sizes |
| `npm run test:e2e` | Playwright integration against the local disposable banking API |

Coverage thresholds are enforced in [vitest.config.ts](../frontend/vitest.config.ts). The suite requires 90% overall statement coverage and 95% statement coverage for authentication, transfers, notifications, the auth provider and the HTTP client. Money helpers and form validation must reach 100% branch coverage. Generated type declarations, test sources and the React entry point are excluded from the application coverage denominator.

## Isolated browser tests

Playwright starts Vite on loopback port 55162 and a separate FastAPI process on 58062. Keep both ports free. The process seeds a temporary SQLite database, uses temporary evidence and report directories, and points the scorer at an unavailable local endpoint. The test-only mail reader exists inside the loopback harness. It reads reset codes from the in-memory delivery adapter. The normal FastAPI entry point has no test mailbox. Use the provided harness only with disposable test accounts.

- [Banking regression](../frontend/e2e/banking.spec.ts) covers transfer holds, payment recovery, staff approval, microphone permission failure, recorded WAV format, live calls, ledger reversal, registration and password changes.
- [Session and risk scenarios](../frontend/e2e/security.spec.ts) exercise tab synchronization, expiry, reset mail, MFA, offline recovery, admin reauthentication, simultaneous clicks, reviewer conflict and rejection. The admin challenge is injected once through Playwright. The subsequent password check and confirmed write use FastAPI.
- [Compatibility](../frontend/e2e/compatibility.spec.ts) runs on the Chromium, Firefox and WebKit projects. It checks Arabic and English, keyboard switching, dashboard widths of 320, 375, 390, 430, 768, 1024, 1440 and 1920 pixels and a transfer using Arabic numerals. Chromium also runs axe against login, the bilingual dashboard, beneficiaries, statements, notifications and transfer entry.
- [Inbox and statement workflows](../frontend/e2e/inbox.spec.ts) exercise the directory, downloads, stale beneficiaries, multiple browser sessions and reconnection.

The full media workflows use Chrome or Chromium with simulated devices. Automated scans cover selected pages and cannot certify WCAG compliance. Physical microphones, screen readers, production email delivery, distributed calling and trained model behavior require separate validation.

## Optional integration tests

Run the [LiveKit test](MEDIA.md) after the regular Playwright server stops. Use `uv sync --locked --extra media` from backend and `docker compose -f docker-compose.media.yml up -d` at the root before `npm run test:media` from frontend. Stop the media server afterwards.

For the built client, follow the [HTTPS rehearsal](STAGING.md). Run `node frontend/scripts/stage.mjs` at the root after the Python TLS check. The browser uses the loopback HTTPS origin with a disposable account. It checks registration, streaming updates, read state, local font loading, Arabic PDF download, logout and browser errors.

## Diagnosing failures

Run `npx playwright test security --project chromium` for just the security scenarios or `npx playwright test compatibility --project webkit` for one compatibility project. Keep the single worker when using the seeded ledger. Use fresh test server processes between runs. Browser failure artifacts in test-results can include test account data. Keep them out of commits.

Run backend verification separately with the Python virtual environment from the locked project. Follow [the banking test notes](PHASE_3.md) for PostgreSQL and Redis. Use dedicated test services because the suite creates and tears down database fixtures.
