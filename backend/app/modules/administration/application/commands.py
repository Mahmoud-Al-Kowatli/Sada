from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Role, User
from app.modules.identity.application.sessions import revoke_all
from app.modules.ledger.application import posting as ledger
from app.services import settings_store as cfg
from app.services.audit import append_audit
from app.shared.domain.exceptions import DomainError
from app.shared.infrastructure.unit_of_work import unit_of_work


class ReversalError(DomainError):
    pass


def update_setting(db: Session, user: User, key: str, value: str) -> None:
    with unit_of_work(db):
        try:
            cfg.set_setting(db, key, value, user.user_id)
        except KeyError as exc:
            raise DomainError("UNKNOWN_SETTING", "الإعداد غير معروف") from exc


def set_roles(db: Session, user: User, user_id: UUID, roles: list[str]) -> dict[str, object]:
    with unit_of_work(db):
        if not roles or len(set(roles)) != len(roles):
            raise DomainError("INVALID_ROLES", "اختر دوراً واحداً على الأقل دون تكرار")
        if user.user_id == user_id and "SYSTEM_ADMIN" not in roles:
            raise DomainError("SELF_DEMOTION", "لا يمكن حذف صلاحيات إدارتك")
        target = db.get(User, user_id, with_for_update=True, populate_existing=True)
        if target is None:
            raise DomainError("USER_NOT_FOUND", "المستخدم غير موجود")
        selected = list(db.scalars(select(Role).where(Role.role_name.in_(roles))))
        if len(selected) != len(roles):
            raise DomainError("UNKNOWN_ROLE", "الدور غير معروف")
        if set(target.role_names()) != set(roles):
            target.roles = selected
            revoke_all(db, target)
        append_audit(
            db,
            event_type="UPDATE_ROLES",
            entity_type="USER",
            entity_id=user_id,
            actor_user_id=user.user_id,
            details={"roles": roles},
        )
    db.refresh(target)
    return {"user_id": target.user_id, "roles": target.role_names()}


def reverse(db: Session, user: User, ledger_tx_id: UUID) -> dict[str, object]:
    with unit_of_work(db):
        try:
            tx = ledger.reverse_transaction(db, ledger_tx_id, actor=user.user_id)
        except ledger.LedgerError as e:
            raise ReversalError(e.code, str(e)) from e
        append_audit(
            db,
            event_type="REVERSE_LEDGER",
            entity_type="LEDGER_TRANSACTION",
            entity_id=tx.ledger_tx_id,
            actor_user_id=user.user_id,
            details={"reversal_of": str(ledger_tx_id)},
        )
    return {"ledger_tx_id": tx.ledger_tx_id, "reversal_of_id": tx.reversal_of_id}
