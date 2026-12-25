"""Join the request session's existing transaction, including reads during authentication."""

import logging
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

from sqlalchemy.orm import Session


@contextmanager
def unit_of_work(db: Session) -> Iterator[None]:
    """Only the outer command owns this boundary. Nested services may flush."""
    if db.info.get("sada_uow"):
        raise RuntimeError("Nested transaction ownership is not allowed")
    db.info["sada_uow"] = True
    cleanup = "evidence_on_rollback"
    try:
        yield
        db.commit()
        cleanup = "evidence_on_commit"
    except BaseException:
        db.rollback()
        raise
    finally:
        db.info.pop("sada_uow", None)
        for key in ("evidence_on_commit", "evidence_on_rollback"):
            paths = db.info.pop(key, [])
            if key == cleanup:
                for path in paths:
                    try:
                        Path(path).unlink(missing_ok=True)
                    except OSError:
                        logging.getLogger(__name__).exception("Evidence cleanup failed")
