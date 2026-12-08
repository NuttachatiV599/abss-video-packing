from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session
from sqlalchemy import desc

from ..database import get_db
from ..models.audit import AuditLog
from ..models.user import User
from ..core.security import require_role

router = APIRouter(prefix="/audit", tags=["audit"])


@router.get("")
def list_audit(limit: int = Query(200, le=1000),
               user: User = Depends(require_role("admin")),
               db: Session = Depends(get_db)):
    rows = db.query(AuditLog).order_by(desc(AuditLog.at)).limit(limit).all()
    return [
        {"id": r.id, "at": r.at.isoformat(), "user_id": r.user_id,
         "station_id": r.station_id, "action": r.action, "detail": r.detail, "ip": r.ip}
        for r in rows
    ]
