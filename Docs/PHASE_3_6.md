# Phase 3.6 verification record

## Customer workflows

The directory supports creation, search, pagination, rename, removal, starting a transfer by saved ID and saving after successful payment. The lookup and save paths share destination eligibility and rate limits. A saved nickname has no effect on the prior-completed-transfer risk rule. The payment flow still revalidates the recipient, currency, daily limit, account status, OTP and idempotency key. Source selection is session-scoped and locked during edits.

The dashboard links to statements, individual receipts, tickets and unread updates. Both /statements and /accounts/:accountId/statement use the same [statement projection](STATEMENTS.md). The [inbox](NOTIFICATIONS.md) replaces the activity feed at /notifications, with a redirect from /activity. It adds seven authenticated notification operations. Beneficiary detail adds one, bringing the documented total from 64 to 72.

## Local verification

| Check | Before | After |
| --- | --- | --- |
| PostgreSQL 16 and Redis 7 | 100 | 111 passing |
| SQLite | 93 passing, 7 skips | 102 passing, 9 service-specific skips |
| Frontend unit and component | 43 | 50 passing |
| Frontend statements | 92.41% | 93.61% |
| Initial entry gzip | 116.57 kB | 120.96 kB |
| Alembic | 0007 | 0008 |

PostgreSQL application coverage measured 3,388 of 3,554 statements (95.33%). Notification domain coverage was 100%. Web notifications measured 99.61%, transfers 98.98%, authentication 96.17% and financial utility branches 100%. CI runs both backend suites, schema comparison, contract regeneration checks, quality checks, production build and browser projects. See [frontend testing](FRONTEND_TESTING.md).

The database tests exercise simultaneous saves, event replay, concurrent read changes, twenty competing submissions of each payment, permission revocation, rollback and a broker outage. The migration tests cover fresh installs, upgrading an older database, preserving balances on the 0007 upgrade and schema parity. Browser scenarios cover recipient eligibility, payment, held and reversed entries, exports, cross-tab read state, reconnection and isolation. A separate Docker check restarted the API and read back the original read timestamp. The Arabic PDF was rendered and inspected.

All 18 browser scenarios passed across the combined run and a targeted rerun of MFA after scoping its selector to the navigation. Node 22 in Linux also passed type checking, lint, formatting, coverage and build.

## Performance sample

With one posted payment in an isolated local Compose database, fifteen in-process samples per operation gave the following medians. Authentication and HTTP are excluded from these SQL counts.

| Projection | Queries | Median |
| --- | --- | --- |
| Statement first page | 3 | 4.04 ms |
| Inbox first page | 1 | 1.31 ms |
| Unread count | 1 | 1.11 ms |

Eight warm HTTP requests per endpoint on the same machine gave 6.64 ms for inbox, 5.72 ms for unread count, 12.37 ms for JSON statement, 18.36 ms for Arabic PDF and 13.91 ms for English CSV. These are small-fixture measurements. No production latency guarantee follows. The application bundle grew by 4.39 kB compressed at entry. Feature screens remain lazy loaded.

## Scope

The Docker rehearsal used an isolated demo AI image. Browser tests include unavailability behavior. Scoring accuracy, production messaging delivery, independent accessibility certification and internet deployment remain outside this record. PostgreSQL is the reference for locking and exact concurrent writes. No historical notifications were fabricated.
