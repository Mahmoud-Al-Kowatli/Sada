"""Human-readable references. Random suffixes avoid count races across workers."""

import datetime as dt
import secrets

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import ReviewCase, SupportTicket, Transfer

_TABLES = {"TRF": Transfer, "TKT": SupportTicket, "REV": ReviewCase}


def next_reference(db: Session, prefix: str) -> str:
    model = _TABLES[prefix]
    year = dt.datetime.now(dt.timezone.utc).year
    while True:
        reference = f"{prefix}-{year}-{secrets.randbelow(10**15):015d}"
        if db.scalar(select(model.reference).where(model.reference == reference)) is None:
            return reference
