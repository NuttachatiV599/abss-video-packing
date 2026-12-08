from datetime import datetime
from pathlib import Path
from fastapi import APIRouter, Depends, HTTPException, UploadFile, File, Form, Header, Query
from fastapi.responses import FileResponse
from pydantic import BaseModel
from sqlalchemy.orm import Session
from sqlalchemy import func, desc

from ..database import get_db
from ..models.recording import Recording
from ..models.station import Station
from ..models.user import User
from ..core.security import get_current_user
from ..core.storage import clip_path, hot_root, file_exists_and_size
from ..config import settings
from .._utils import audit

router = APIRouter(prefix="/recordings", tags=["recordings"])


def _rec_out(r: Recording, db: Session) -> dict:
    st = db.query(Station).get(r.station_id)
    u = db.query(User).get(r.user_id) if r.user_id else None
    return {
        "id": r.id, "order_code": r.order_code, "part": r.part,
        "station_id": r.station_id, "station_code": st.code if st else "?",
        "station_name": st.name if st else "?",
        "user_id": r.user_id, "user_name": u.full_name if u else None,
        "started_at": r.started_at.isoformat(),
        "duration_s": r.duration_s, "size_bytes": r.size_bytes,
        "tier": r.tier, "status": r.status, "stop_reason": r.stop_reason,
        "legal_hold": r.legal_hold,
    }


@router.get("")
def list_recordings(
    order_code: str | None = None,
    station_id: int | None = None,
    user_id: int | None = None,
    date_from: str | None = None,
    date_to: str | None = None,
    limit: int = Query(50, le=200),
    offset: int = 0,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    q = db.query(Recording)
    if user.role == "packer" and user.station_id:
        q = q.filter(Recording.station_id == user.station_id)
    if order_code:
        q = q.filter(Recording.order_code.ilike(f"%{order_code}%"))
    if station_id:
        q = q.filter(Recording.station_id == station_id)
    if user_id:
        q = q.filter(Recording.user_id == user_id)
    if date_from:
        q = q.filter(Recording.started_at >= datetime.fromisoformat(date_from))
    if date_to:
        q = q.filter(Recording.started_at <= datetime.fromisoformat(date_to))
    total = q.count()
    items = q.order_by(desc(Recording.started_at)).offset(offset).limit(limit).all()
    return {"total": total, "items": [_rec_out(r, db) for r in items]}


@router.get("/{rec_id}")
def get_recording(rec_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    r = db.query(Recording).get(rec_id)
    if not r:
        raise HTTPException(404)
    if user.role == "packer" and user.station_id != r.station_id:
        raise HTTPException(403)
    return _rec_out(r, db)


@router.get("/{rec_id}/media-url")
def media_url(rec_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    r = db.query(Recording).get(rec_id)
    if not r:
        raise HTTPException(404)
    return {"url": f"/api/recordings/{rec_id}/stream"}


@router.get("/{rec_id}/stream")
def stream_file(rec_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    r = db.query(Recording).get(rec_id)
    if not r:
        raise HTTPException(404)
    full = Path(settings.storage_root) / r.file_path
    if not full.exists():
        raise HTTPException(404, "file not on disk")
    return FileResponse(full, media_type="video/mp4", filename=f"{r.order_code}.mp4")


@router.delete("/{rec_id}", status_code=204)
def delete_recording(rec_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    if user.role not in ("admin", "manager"):
        raise HTTPException(403)
    r = db.query(Recording).get(rec_id)
    if not r:
        raise HTTPException(404)
    if r.legal_hold:
        raise HTTPException(409, "legal hold — cannot delete")
    full = Path(settings.storage_root) / r.file_path
    if full.exists():
        full.unlink()
    audit(db, user.id, "recording_delete", {"rec_id": rec_id, "order": r.order_code})
    db.delete(r); db.commit()


@router.post("/{rec_id}/hold")
def toggle_hold(rec_id: int, hold: bool, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    if user.role not in ("admin", "manager"):
        raise HTTPException(403)
    r = db.query(Recording).get(rec_id)
    if not r:
        raise HTTPException(404)
    r.legal_hold = hold
    db.commit()
    audit(db, user.id, "recording_hold", {"rec_id": rec_id, "hold": hold})
    return {"id": rec_id, "legal_hold": hold}


# ---------- Agent upload endpoint (device_token) ----------

@router.post("/upload", status_code=201)
async def upload_clip(
    file: UploadFile = File(...),
    order_code: str = Form(...),
    started_at: str = Form(...),  # ISO
    duration_s: int = Form(...),
    stop_reason: str = Form("scan"),
    part: int = Form(1),
    badge_code: str | None = Form(None),
    x_device_token: str | None = Header(default=None),
    db: Session = Depends(get_db),
):
    if not x_device_token:
        raise HTTPException(401, "missing device token")
    st = db.query(Station).filter(Station.device_token == x_device_token, Station.active == True).first()
    if not st:
        raise HTTPException(401, "invalid device token")
    user_id = None
    if badge_code:
        u = db.query(User).filter(User.badge_code == badge_code).first()
        user_id = u.id if u else None

    when = datetime.fromisoformat(started_at.replace("Z", ""))
    dest = clip_path("hot", st.code, when, order_code)
    size = 0
    with dest.open("wb") as f:
        while True:
            chunk = await file.read(1024 * 1024)
            if not chunk:
                break
            f.write(chunk)
            size += len(chunk)

    rel_path = str(dest.relative_to(settings.storage_root))
    rec = Recording(
        order_code=order_code, part=part, station_id=st.id, user_id=user_id,
        started_at=when, duration_s=duration_s, size_bytes=size,
        file_path=rel_path, tier="hot", status="ready", stop_reason=stop_reason,
        uploaded_bytes=size,
    )
    db.add(rec); db.commit(); db.refresh(rec)
    return {"id": rec.id, "file_path": rel_path, "size_bytes": size}
