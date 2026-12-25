"""Shared fixed-window limits. A bounded in-process counter supports offline demos."""

import hashlib
import threading
import time
from functools import lru_cache

from redis import Redis
from redis.backoff import NoBackoff
from redis.exceptions import RedisError
from redis.retry import Retry

from app.core.config import get_settings
from app.shared.domain.exceptions import DomainError

_local: dict[str, tuple[float, int]] = {}
_lock = threading.Lock()


@lru_cache(maxsize=2)
def client(url: str) -> Redis:
    return Redis.from_url(url, socket_timeout=2, socket_connect_timeout=2, retry=Retry(NoBackoff(), 0))


def throttle(bucket: str, subject: str, maximum: int, seconds: int = 60) -> int:
    settings = get_settings()
    key = "sada:limit:" + bucket + ":" + hashlib.sha256(subject.encode()).hexdigest()
    if settings.redis_limits:
        try:
            counter = client(settings.redis_url)
            with counter.pipeline(transaction=True) as pipe:
                pipe.incr(key)
                pipe.expire(key, seconds, nx=True)
                count = int(pipe.execute()[0])
        except RedisError as exc:
            raise DomainError("DELIVERY_UNAVAILABLE", "تعذر التحقق من حدود الطلبات") from exc
    else:
        with _lock:
            now = time.monotonic()
            if len(_local) > 10000:
                for old in [k for k, v in _local.items() if v[0] <= now]:
                    del _local[old]
                if len(_local) > 10000 and key not in _local:
                    raise DomainError("RATE_LIMITED", "يرجى المحاولة لاحقاً")
            expiry, old_count = _local.get(key, (now + seconds, 0))
            if now >= expiry:
                expiry, old_count = now + seconds, 0
            count = old_count + 1
            _local[key] = (expiry, count)
    if count > maximum:
        raise DomainError("RATE_LIMITED", "تجاوزت عدد المحاولات. يرجى المحاولة لاحقاً")
    return count
