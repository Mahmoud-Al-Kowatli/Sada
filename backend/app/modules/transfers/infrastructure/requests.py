"""Reserve the client key in the same transaction as the payment.

A concurrent insert waits for the first writer and either owns a rolled-back
reservation or reads the committed response, including the original status.
"""

import hashlib
import json
from decimal import Decimal
from uuid import UUID

from sqlalchemy.dialects.postgresql import insert as postgres_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.orm import Session

from app.models.banking import PaymentRequest
from app.shared.domain.exceptions import DomainError


def reserve(
    db: Session, user: UUID, key: str, source: UUID, destination: str, amount: Decimal, note: str | None
) -> PaymentRequest:
    payload = json.dumps([str(source), destination, format(amount, ".2f"), note], ensure_ascii=False)
    fingerprint = hashlib.sha256(payload.encode()).hexdigest()
    insert = postgres_insert if db.get_bind().dialect.name == "postgresql" else sqlite_insert
    stmt = (
        insert(PaymentRequest)
        .values(user_id=user, key=key, fingerprint=fingerprint)
        .on_conflict_do_nothing(index_elements=["user_id", "key"])
    )
    db.execute(stmt)
    row = db.get(PaymentRequest, (user, key))
    assert row is not None
    if row.fingerprint != fingerprint:
        raise DomainError("IDEMPOTENCY_CONFLICT", "استُخدم مفتاح العملية لتحويل مختلف")
    return row
