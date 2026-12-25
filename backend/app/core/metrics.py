"""Process-local HTTP metrics. No path, account or payload labels."""

from collections import Counter
from threading import Lock

_lock = Lock()
_counts: Counter[str] = Counter()
_elapsed = 0.0


def record(status: int, seconds: float) -> None:
    global _elapsed
    with _lock:
        _counts[str(status // 100) + "xx"] += 1
        _elapsed += seconds


def snapshot() -> list[str]:
    with _lock:
        return [
            "# TYPE sada_http_responses_total counter",
            *[
                f'sada_http_responses_total{{status="{code}"}} {count}'
                for code, count in sorted(_counts.items())
            ],
            "# TYPE sada_http_duration_seconds_total counter",
            f"sada_http_duration_seconds_total {_elapsed:.6f}",
        ]
