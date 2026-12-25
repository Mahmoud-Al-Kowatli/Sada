# Recipient inbox

A notification belongs to one user. A banking command writes the change, audit record and notification using the same SQLAlchemy transaction. The domain catalog determines the category, priority, resource and required permission. Recipient and event ID are unique. A transition and its source form the deduplication key. One-off identity and account changes have their own occurrence IDs. Replaying a payment uses the original stored payment result. An inbox mutation never calls settlement.

| Audience | Events | Link |
| --- | --- | --- |
| Sender | Held, sent, accepted and settled, rejected with release, reversed | Transfer receipt |
| Recipient | Received after posting, reversed | Transfer receipt |
| Account owner | Frozen or unfrozen | Statement |
| Request owner | Submitted, in review, approved, rejected, limit or contact changed | Ticket |
| Identity owner | Sign-in, password changed or reset, MFA enabled or disabled, all sessions revoked, refresh reuse | Profile |
| Case reviewers | Transfer or support case, submitted request, unavailable assessment | Case or queue |
| Support staff | Waiting call | Call queue |
| Reconciliation or operations administrators | Discrepancy or terminal job failure | Reconciliation run or jobs |

The sign-in message indicates a session was issued. It makes no claim about a physical device. Data is limited to the reference, amount and currency when applicable. Credentials, fraud rules, audio, personal contact values and rationale are excluded. Staff delivery uses current role grants, excludes the requester on review and call events, and checks permission again on every read. The linked API performs its own authorization. Losing access hides a row and excludes it from unread counts.

## Reading and live delivery

All routes are relative to `/api/v1/notifications`. GET lists newest first, with optional category, unread, limit and cursor. The cursor is the last returned UUID, resolved within the same recipient scope. GET /unread-count and GET /{id} are scoped identically. PATCH /{id}/read and /unread are idempotent. POST /read-all accepts a through UUID from the first visible page, so subsequent arrivals remain unread. Browser writes use the regular CSRF flow. GET /stream sends only refresh hints and expiry signals. Every connection checks its session on open and at each tick in a short-lived database session.

With SADA_REDIS_INBOX=true a post-commit hook publishes one hint per affected recipient. The subscriber rechecks PostgreSQL at least every ten seconds. Without Redis the stream checks every three seconds. The web client reconnects at one to thirty seconds and refreshes every fifteen seconds while visible. Logout closes the stream and clears the in-memory query cache. Configure proxies to disable buffering for the stream. Redis holds no inbox history. An interruption can delay refresh but does not undo a commit.

Revision 0008 starts an empty inbox. Older operations remain in account history. Downgrading removes inbox history. Back up the database before a downgrade. There is no external delivery or automatic notification retention policy in this milestone.
