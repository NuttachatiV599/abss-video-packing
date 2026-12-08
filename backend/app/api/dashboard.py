from datetime import datetime, timedelta
from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session
from sqlalchemy import func

from ..database import get_db
from ..models.recording import Recording
from ..models.station import Station
from ..core.security import get_current_user
from ..core.storage import disk_free_gb
from ..config import settings as app_settings

router = APIRouter(prefix="/dashboard", tags=["dashboard"])


def _is_online(s: Station) -> bool:
    return bool(s.last_heartbeat and (datetime.utcnow() - s.last_heartbeat) < timedelta(seconds=45))


@router.get("")
def dashboard(user=Depends(get_current_user), db: Session = Depends(get_db)):
    sts = db.query(Station).filter(Station.active == True).all()
    stations_online = sum(1 for s in sts if _is_online(s))
    today_start = datetime.utcnow().replace(hour=0, minute=0, second=0, microsecond=0)
    month_start = today_start.replace(day=1)
    orders_today = db.query(func.count(Recording.id)).filter(Recording.started_at >= today_start).scalar() or 0
    orders_month = db.query(func.count(Recording.id)).filter(Recording.started_at >= month_start).scalar() or 0
    orders_total = db.query(func.count(Recording.id)).scalar() or 0
    cameras_online = sum(1 for s in sts if _is_online(s) and (s.status or {}).get("camera_ok") is not False)
    cameras_down = sum(1 for s in sts if _is_online(s) and (s.status or {}).get("camera_ok") is False)
    upload_backlog = sum((s.status or {}).get("queue_len", 0) for s in sts if _is_online(s))
    needs_attention = []
    for s in sts:
        online = _is_online(s)
        st = s.status or {}
        if not online:
            needs_attention.append({"code": s.code, "name": s.name, "reason": "offline",
                                    "last_heartbeat": s.last_heartbeat.isoformat() if s.last_heartbeat else None})
        elif st.get("camera_ok") is False:
            needs_attention.append({"code": s.code, "name": s.name, "reason": "camera_lost",
                                    "last_heartbeat": s.last_heartbeat.isoformat() if s.last_heartbeat else None})
    return {
        "orders_today": orders_today, "orders_month": orders_month, "orders_all_time": orders_total,
        "stations_total": len(sts), "stations_online": stations_online,
        "stations_offline": len(sts) - stations_online,
        "cameras_online": cameras_online, "cameras_down": cameras_down,
        "upload_backlog": upload_backlog,
        "avg_pack_time_s": None, "median_duration_s": None,
        "latest_version": "1.0.0",
        "needs_attention": needs_attention[:10],
        "disk_free_gb": disk_free_gb(app_settings.storage_root),
    }
