from fastapi import APIRouter, Depends
from fastapi.responses import PlainTextResponse
from sqlalchemy.orm import Session

from app.api.deps import require_permission
from app.core.db import get_db
from app.core.metrics import snapshot
from app.models import User
from app.modules.administration.application.operations import gauges

router = APIRouter(tags=["operations"])


@router.get("/admin/metrics", response_class=PlainTextResponse)
def metrics(user: User = Depends(require_permission("security.view")), db: Session = Depends(get_db)):
    lines = snapshot()
    for name, value in gauges(db).items():
        lines.extend([f"# TYPE sada_{name} gauge", f"sada_{name} {value}"])
    return PlainTextResponse("\n".join(lines) + "\n", media_type="text/plain; version=0.0.4")
