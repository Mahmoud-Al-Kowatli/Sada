"""Hints only. The database is authoritative, including after missed Redis messages."""

import asyncio
import logging
import time
from collections.abc import AsyncGenerator, AsyncIterator, Callable
from functools import lru_cache
from uuid import UUID

from redis import Redis
from redis.asyncio import Redis as AsyncRedis
from redis.backoff import NoBackoff
from redis.exceptions import RedisError
from redis.retry import Retry
from sqlalchemy import event
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.shared.domain.exceptions import DomainError


def channel(uid: UUID) -> str:
    return f"sada:inbox:{uid}"


@lru_cache(maxsize=2)
def publisher(url: str) -> Redis:
    return Redis.from_url(url, socket_connect_timeout=0.3, socket_timeout=0.3, retry=Retry(NoBackoff(), 0))


@event.listens_for(Session, "after_rollback")
def discard(db: Session) -> None:
    db.info.pop("inbox_changes", None)


@event.listens_for(Session, "after_commit")
def publish(db: Session) -> None:
    if db.in_nested_transaction():
        return
    ids = db.info.pop("inbox_changes", None)
    if not ids or not get_settings().redis_inbox:
        return
    try:
        with publisher(get_settings().redis_url).pipeline(transaction=False) as pipe:
            for uid in ids:
                pipe.publish(channel(uid), "changed")
            pipe.execute()
    except Exception:
        # The transaction is committed. A failed hint must never cause a payment retry.
        logging.getLogger(__name__).warning("Inbox publish unavailable")


async def ticks(uid: UUID) -> AsyncGenerator[None, None]:
    if get_settings().redis_inbox:
        try:
            async with AsyncRedis.from_url(
                get_settings().redis_url, socket_connect_timeout=1, socket_timeout=15
            ) as client:
                async with client.pubsub() as sub:
                    await sub.subscribe(channel(uid))
                    while True:
                        await sub.get_message(ignore_subscribe_messages=True, timeout=10)
                        yield None
        except (RedisError, OSError):
            logging.getLogger(__name__).warning("Inbox live hints unavailable")
    while True:
        await asyncio.sleep(3)
        yield None


async def events(uid: UUID, check: Callable[[], str], initial: str) -> AsyncIterator[str]:
    yield ": connected\n\n"
    previous = initial
    last = time.monotonic()
    stream = ticks(uid)
    try:
        async for _ in stream:
            try:
                current = await asyncio.to_thread(check)
            except DomainError:
                yield "event: expired\ndata: {}\n\n"
                return
            if current != previous:
                previous = current
                last = time.monotonic()
                yield "data: {}\n\n"
            elif time.monotonic() - last >= 10:
                last = time.monotonic()
                yield ": heartbeat\n\n"
    finally:
        await stream.aclose()
