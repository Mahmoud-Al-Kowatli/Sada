"""A closed catalog. Never accept free-form audit, identity or evidence data."""

from dataclasses import dataclass
from uuid import NAMESPACE_URL, UUID, uuid5


@dataclass(frozen=True)
class Policy:
    category: str
    resource: str
    permission: str | None = None
    priority: str = "important"
    staff: bool = False


def payment(priority: str = "important") -> Policy:
    return Policy("financial", "transfer", "transfers.view_own", priority)


def support(priority: str = "important") -> Policy:
    return Policy("support", "ticket", "tickets.manage", priority)


def security(priority: str = "important") -> Policy:
    return Policy("security", "profile", priority=priority)


def staff(resource: str, permission: str, priority: str = "important") -> Policy:
    return Policy("system", resource, permission, priority, True)


CATALOG = {
    "SENT": payment("normal"),
    "RECEIVED": payment("normal"),
    "HELD": payment(),
    "SETTLED": payment(),
    "RELEASED": payment(),
    "REVERSED": payment(),
    "FROZEN": Policy("financial", "account", "accounts.view", "urgent"),
    "UNFROZEN": Policy("financial", "account", "accounts.view"),
    "SUBMITTED": support("normal"),
    "UNDER_REVIEW": support("normal"),
    "APPROVED": support(),
    "REJECTED": support(),
    "LIMIT_CHANGED": support(),
    "CONTACT_CHANGED": support(),
    "SIGNED_IN": security(),
    "PASSWORD_CHANGED": security("urgent"),
    "PASSWORD_RESET": security("urgent"),
    "MFA_ENABLED": security(),
    "MFA_DISABLED": security("urgent"),
    "SESSIONS_REVOKED": security(),
    "REFRESH_REUSE": security("urgent"),
    "TRANSFER_REVIEW": staff("case", "cases.view", "urgent"),
    "SUPPORT_REVIEW": staff("case", "cases.view"),
    "REQUEST_WAITING": staff("assessment", "cases.view"),
    "CALL_WAITING": staff("calls", "calls.answer"),
    "DISCREPANCY": staff("reconciliation", "ledger.reconcile", "urgent"),
    "JOB_FAILED": staff("delivery", "jobs.manage", "urgent"),
    "AI_UNAVAILABLE": staff("assessment", "cases.view"),
}


def event_id(kind: str, source: UUID) -> UUID:
    return uuid5(NAMESPACE_URL, f"sada/inbox/{kind}/{source}")


def payload(reference: str | None, amount: str | None, currency: str | None) -> dict[str, str]:
    result = {}
    if reference:
        result["reference"] = reference
    if amount and currency:
        result.update(amount=amount, currency=currency)
    return result
