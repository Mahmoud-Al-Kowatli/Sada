"""System administration: settings, users/roles, audit log, ledger view and reversal."""

import uuid

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app import schemas as out
from app.api.deps import require_permission
from app.core.config import get_settings
from app.core.db import get_db
from app.models import User
from app.modules.administration.application import commands, queries
from app.schemas import AuditOut, SettingsOut, SettingUpdateIn
from app.services import settings_store as cfg
from app.services.model_reports import Report, load_reports

router = APIRouter(prefix="/admin", tags=["admin"])
admin = require_permission("users.manage")


@router.get("/model-reports", response_model=list[Report])
def reports(user: User = Depends(require_permission("reports.export"))):
    return load_reports(get_settings().model_reports_dir)


@router.get("/settings", response_model=SettingsOut)
def get_settings_(user: User = Depends(require_permission("settings.view")), db: Session = Depends(get_db)):
    return SettingsOut(settings=cfg.all_settings(db))


@router.put("/settings", response_model=SettingsOut)
def update_setting(
    body: SettingUpdateIn,
    user: User = Depends(require_permission("settings.update", recent=True)),
    db: Session = Depends(get_db),
):
    commands.update_setting(db, user, body.key, body.value)
    return SettingsOut(settings=cfg.all_settings(db))


@router.get("/stats", response_model=dict[str, int])
def stats(user: User = Depends(require_permission("cases.view")), db: Session = Depends(get_db)):
    return queries.stats(db)


@router.get("/users", response_model=list[out.AdminUserOut])
def users(
    search: str = Query("", max_length=200),
    limit: int = Query(100, ge=1, le=500),
    offset: int = Query(0, ge=0),
    user: User = Depends(admin),
    db: Session = Depends(get_db),
):
    return queries.users(db, limit, offset, search)


@router.put("/users/{user_id}/roles", response_model=out.RolesOut)
def set_roles(
    user_id: uuid.UUID,
    roles: list[str],
    user: User = Depends(require_permission("users.manage", recent=True)),
    db: Session = Depends(get_db),
):
    return commands.set_roles(db, user, user_id, roles)


@router.get("/audit", response_model=list[AuditOut])
def audit(
    offset: int = Query(0, ge=0),
    limit: int = Query(100, ge=1, le=500),
    user: User = Depends(require_permission("audit.view")),
    db: Session = Depends(get_db),
):
    return queries.audit(db, limit, offset)


@router.get("/ledger", response_model=list[out.LedgerOut])
def ledger_view(
    offset: int = Query(0, ge=0),
    limit: int = Query(100, ge=1, le=500),
    user: User = Depends(require_permission("ledger.view")),
    db: Session = Depends(get_db),
):
    return queries.ledger_view(db, limit, offset)


@router.post("/ledger/{ledger_tx_id}/reverse", response_model=out.ReversalOut)
def reverse(
    ledger_tx_id: uuid.UUID,
    user: User = Depends(require_permission("ledger.reverse", recent=True)),
    db: Session = Depends(get_db),
):
    return commands.reverse(db, user, ledger_tx_id)


@router.get("/permissions", response_model=dict[str, list[str]])
def permissions(user: User = Depends(require_permission("security.view")), db: Session = Depends(get_db)):
    return queries.permissions(db)


@router.get("/security-events", response_model=list[out.SecurityEventOut])
def events(
    limit: int = Query(100, ge=1, le=500),
    offset: int = Query(0, ge=0),
    user: User = Depends(require_permission("security.view")),
    db: Session = Depends(get_db),
):
    return queries.security_events(db, limit, offset)
