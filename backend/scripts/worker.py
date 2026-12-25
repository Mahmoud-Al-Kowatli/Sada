"""Run beside the API, with the same database, Redis and evidence storage."""

import logging
import time
from uuid import UUID

from redis import Redis

from app.core.config import get_settings
from app.modules.ledger.application.reconcile import reconcile_if_due
from app.services.delivery import QUEUE, expire_evidence, process, refill


def run():
    queue = Redis.from_url(get_settings().redis_url, socket_timeout=3, decode_responses=True)
    next_cleanup = 0.0
    next_check = 0.0
    while True:
        if time.monotonic() >= next_check:
            try:
                report = reconcile_if_due(get_settings().reconciliation_hours)
                if report and report.issue_count:
                    logging.warning(
                        "Reconciliation %s needs review (%s issues)", report.run_id, report.issue_count
                    )
            except Exception:
                logging.exception("Scheduled reconciliation failed")
            next_check = time.monotonic() + 60
        try:
            if time.monotonic() >= next_cleanup:
                expire_evidence()
                next_cleanup = time.monotonic() + 60
            event = queue.spop(QUEUE)
            if event is None:
                refill(queue)
                if not queue.scard(QUEUE):
                    time.sleep(1)
            else:
                process(UUID(event))
        except Exception:
            logging.exception("Delivery worker will retry")
            time.sleep(2)


if __name__ == "__main__":
    run()
