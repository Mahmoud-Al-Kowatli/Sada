import datetime as dt
from uuid import UUID

from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from app.models import Delivery
from app.models.entities import WorkerHeartbeat
from app.services.audit import append_audit
from app.shared.domain.exceptions import DomainError
from app.shared.infrastructure.unit_of_work import unit_of_work


def heartbeat(db: Session, worker: UUID, mode: str) -> None:
    now = dt.datetime.now(dt.UTC)
    with unit_of_work(db):
        db.merge(WorkerHeartbeat(worker_id=worker, seen_at=now, mode=mode))
        db.execute(delete(WorkerHeartbeat).where(WorkerHeartbeat.seen_at < now - dt.timedelta(days=1)))


def overview(db: Session, state: str | None, limit: int, offset: int) -> dict[str, object]:
    query = select(Delivery)
    if state:
        query = query.where(Delivery.state == state)
    items = db.scalars(
        query.order_by(Delivery.due_at.desc(), Delivery.event_id.desc()).limit(limit).offset(offset)
    ).all()
    counts = {s: n for s, n in db.execute(select(Delivery.state, func.count()).group_by(Delivery.state))}
    cutoff = dt.datetime.now(dt.UTC) - dt.timedelta(seconds=60)
    workers = [
        {
            "worker_id": w.worker_id,
            "seen_at": w.seen_at,
            "mode": w.mode,
            "healthy": w.seen_at.replace(tzinfo=dt.UTC) >= cutoff,
        }
        for w in db.scalars(select(WorkerHeartbeat).order_by(WorkerHeartbeat.seen_at.desc()).limit(100))
    ]
    return {"items": items, "workers": workers, "counts": counts}


def retry(db: Session, actor: UUID, event_id: UUID) -> None:
    with unit_of_work(db):
        job = db.get(Delivery, event_id, with_for_update=True, populate_existing=True)
        if not job:
            raise DomainError("NOT_FOUND", "المهمة غير موجودة")
        if job.state != "FAILED":
            raise DomainError("JOB_NOT_FAILED", "يمكن إعادة محاولة المهام الفاشلة فقط")
        append_audit(
            db,
            event_type="RETRY_DELIVERY",
            actor_user_id=actor,
            entity_type="DELIVERY",
            entity_id=event_id,
            details={"attempts": job.attempts, "failure": job.failure, "cycle": job.retries + 1},
        )
        job.state = "PENDING"
        job.attempts = 0
        job.failure = None
        job.retries += 1
        job.updated_at = job.due_at = dt.datetime.now(dt.UTC)
