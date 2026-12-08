from datetime import datetime
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session

from ..database import get_db
from ..models.license import License
from ..models.station import Station
from ..models.user import User
from ..core.security import require_role, get_current_user
from ..core.license_verify import verify_license, fingerprint
from ..config import settings
from .._utils import audit

router = APIRouter(prefix="/license", tags=["license"])

TRIAL_MAX_STATIONS = 5


def _current(db: Session) -> License | None:
    return db.query(License).filter(License.active == True).order_by(License.id.desc()).first()


@router.get("")
def status(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    lic = _current(db)
    total = db.query(Station).filter(Station.active == True).count()
    if not lic:
        return {
            "mode": "trial", "max_stations": TRIAL_MAX_STATIONS,
            "total_stations": total,
            "licensed_stations": min(total, TRIAL_MAX_STATIONS),
            "unlicensed_stations": max(0, total - TRIAL_MAX_STATIONS),
            "customer": None, "expires_at": None,
        }
    return {
        "mode": "licensed", "max_stations": lic.max_stations,
        "customer": lic.customer, "expires_at": lic.expires_at.isoformat() if lic.expires_at else None,
        "features": lic.features, "order_no": lic.order_no,
        "total_stations": total,
        "licensed_stations": min(total, lic.max_stations),
        "unlicensed_stations": max(0, total - lic.max_stations),
        "activated_at": lic.activated_at.isoformat(),
    }


class ActivateIn(BaseModel):
    key: str


@router.post("/activate")
def activate(body: ActivateIn, user: User = Depends(require_role("admin")), db: Session = Depends(get_db)):
    payload = verify_license(body.key, settings.license_master_secret)
    if not payload:
        raise HTTPException(400, "License key ไม่ถูกต้องหรือหมดอายุ")
    # Deactivate current
    for old in db.query(License).filter(License.active == True).all():
        old.active = False
    exp = payload.get("expires_at")
    lic = License(
        key_fingerprint=fingerprint(body.key),
        customer=payload.get("customer", ""),
        order_no=payload.get("order_no", ""),
        max_stations=int(payload.get("max_stations", 0)),
        expires_at=datetime.fromisoformat(exp.replace("Z", "+00:00")).replace(tzinfo=None) if exp else None,
        features=payload.get("features", {}),
        raw_key=body.key,
        active=True,
    )
    db.add(lic); db.commit(); db.refresh(lic)
    audit(db, user.id, "license_activate", {"customer": lic.customer, "max_stations": lic.max_stations})
    return status(user, db)


@router.post("/deactivate")
def deactivate(user: User = Depends(require_role("admin")), db: Session = Depends(get_db)):
    for lic in db.query(License).filter(License.active == True).all():
        lic.active = False
    db.commit()
    audit(db, user.id, "license_deactivate", {})
    return status(user, db)


@router.get("/stations")
def licensed_stations(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    lic = _current(db)
    cap = lic.max_stations if lic else TRIAL_MAX_STATIONS
    sts = db.query(Station).filter(Station.active == True).order_by(Station.code).all()
    return [
        {"id": s.id, "code": s.code, "name": s.name, "licensed": i < cap}
        for i, s in enumerate(sts)
    ]
