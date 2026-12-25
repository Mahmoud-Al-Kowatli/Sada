"""Default role grants when a role is provisioned."""

CUSTOMER = (
    "accounts.view",
    "transfers.create",
    "transfers.view_own",
    "beneficiaries.manage",
    "tickets.manage",
    "calls.start",
)
REVIEW = (
    "cases.view",
    "cases.claim",
    "cases.decide",
    "evidence.read",
    "calls.answer",
    "ledger.view",
    "audit.view",
    "settings.view",
)
MANAGE = (
    "users.manage",
    "settings.update",
    "ledger.reverse",
    "accounts.freeze",
    "ledger.reconcile",
    "reports.export",
    "security.view",
    "jobs.manage",
)
GRANTS = {"CUSTOMER": CUSTOMER, "REVIEW_EMPLOYEE": REVIEW, "SYSTEM_ADMIN": REVIEW + MANAGE}
