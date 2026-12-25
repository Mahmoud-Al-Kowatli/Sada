"""Run beside the API, with the same database, Redis and evidence storage."""

import logging
import signal
import time
from threading import Event
from uuid import UUID, uuid4

from redis import Redis
from redis.backoff import NoBackoff
from redis.exceptions import RedisError
from redis.retry import Retry

from app.core.config import get_settings
from app.core.db import SessionLocal
from app.modules.administration.application.jobs import heartbeat
from app.modules.ledger.application.reconcile import reconcile_if_due
from app.services.delivery import QUEUE, due_ids, expire_evidence, process, refill


def take(queue):
    try:
        key = queue.spop(QUEUE)
        if not key:
            refill(queue)
            key = queue.spop(QUEUE)
        return (UUID(key) if key else None), "redis"
    except (RedisError, ValueError):
        due = due_ids()
        return (due[0] if due else None), "database"


def run():
    stop = Event()
    for sig in (signal.SIGINT, signal.SIGTERM):
        signal.signal(sig, lambda *_: stop.set())
    worker = uuid4()
    queue = Redis.from_url(
        get_settings().redis_url,
        socket_connect_timeout=1,
        socket_timeout=2,
        decode_responses=True,
        retry=Retry(NoBackoff(), 0),
    )
    next_maintenance = next_beat = 0.0
    previous = None
    try:
        while not stop.is_set():
            if time.monotonic() >= next_maintenance:
                for task in (expire_evidence, lambda: reconcile_if_due(get_settings().reconciliation_hours)):
                    try:
                        task()
                    except Exception:
                        logging.exception("Worker maintenance failed")
                next_maintenance = time.monotonic() + 60
            try:
                key, mode = take(queue)
                if time.monotonic() >= next_beat or mode != previous:
                    with SessionLocal() as db:
                        heartbeat(db, worker, mode)
                    next_beat = time.monotonic() + 10
                    previous = mode
                if key is None:
                    stop.wait(1)
                else:
                    process(key)
            except Exception:
                logging.exception("Delivery worker will retry")
                stop.wait(2)
    finally:
        queue.close()


if __name__ == "__main__":
    run()
