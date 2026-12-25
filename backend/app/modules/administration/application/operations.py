import datetime as dt

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import Delivery
from app.models.banking import ReconciliationRun
from app.models.entities import WorkerHeartbeat


def gauges(db: Session) -> dict[str, int]:
    now = dt.datetime.now(dt.UTC)
    pending = Delivery.state == "PENDING"
    workers = db.scalar(
        select(func.count())
        .select_from(WorkerHeartbeat)
        .where(WorkerHeartbeat.seen_at >= now - dt.timedelta(seconds=60))
    )
    row = db.execute(
        select(
            func.count().filter(pending),
            func.count().filter(Delivery.state == "FAILED"),
            func.min(Delivery.due_at).filter(pending),
        )
    ).one()
    oldest = row[2]
    delay = max(0, int((now - oldest.replace(tzinfo=dt.UTC)).total_seconds())) if oldest else 0
    run = db.scalar(select(ReconciliationRun).order_by(ReconciliationRun.created_at.desc()).limit(1))
    return {
        "workers_healthy": int(workers or 0),
        "jobs_pending": row[0],
        "jobs_failed": row[1],
        "job_lag_seconds": delay,
        "reconciliation_issues": run.issue_count if run else -1,
        "reconciliation_timestamp_seconds": int(run.created_at.replace(tzinfo=dt.UTC).timestamp())
        if run
        else 0,
    }
