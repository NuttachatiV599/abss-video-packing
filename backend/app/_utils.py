"""Small shared helpers."""
from datetime import datetime, timezone
import secrets
import json
from sqlalchemy.orm import Session


def dt_utc() -> datetime:
    return datetime.utcnow()


def gen_token(prefix: str = "dev_", nbytes: int = 24) -> str:
    return prefix + secrets.token_hex(nbytes)


def audit(db: Session, user_id, action: str, detail: dict | None = None, station_id=None, ip: str | None = None):
    from .models.audit import AuditLog
    row = AuditLog(
        user_id=user_id, station_id=station_id, action=action,
        detail=json.dumps(detail or {}, ensure_ascii=False, default=str),
        ip=ip,
    )
    db.add(row)
    db.commit()
    return row
