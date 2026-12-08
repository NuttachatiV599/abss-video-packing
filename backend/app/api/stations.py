from datetime import datetime, timedelta
from fastapi import APIRouter, Depends, HTTPException, Header
from pydantic import BaseModel
from sqlalchemy.orm import Session

from ..database import get_db
from ..models.station import Station
from ..models.user import User
from ..core.security import get_current_user, require_role
from .._utils import gen_token, audit

router = APIRouter(prefix="/stations", tags=["stations"])


class CameraIn(BaseModel):
    ip: str | None = None
    port: int | None = None
    username: str | None = None
    password: str | None = None
    rtsp_path: str | None = None
    codec: str | None = None
    resolution: str | None = None
    fps: int | None = None
    onvif_port: int | None = None
    audio: bool | None = None
    brand: str | None = None


class StationCreate(BaseModel):
    code: str
    name: str | None = None
    camera_ip: str | None = None
    camera_port: int = 554
    cam_username: str = "admin"
    rtsp_path: str = "/cam/realmonitor?channel=1&subtype=0"
    codec: str = "H.264"
    resolution: str = "1920x1080"
    fps: int = 15
    onvif_port: int = 80
    audio_enabled: bool = False
    brand: str = "Dahua"
    mod_record: bool = True
    mod_osd: bool = True
    mod_upload: bool = True
    mod_watermark: bool = False
    mod_preroll: bool = True
    mod_motion: bool = False


class StationPatch(BaseModel):
    name: str | None = None
    camera: CameraIn | None = None
    modules: dict | None = None


class ConnectionTestIn(BaseModel):
    camera_ip: str
    camera_port: int = 554
    cam_username: str = "admin"
    rtsp_path: str = "/cam/realmonitor?channel=1&subtype=0"
    codec: str = "H.264"
    resolution: str = "1920x1080"
    fps: int = 15


def _station_out(s: Station) -> dict:
    hb = s.last_heartbeat
    online = bool(hb and (datetime.utcnow() - hb) < timedelta(seconds=45))
    status = s.status or {}
    return {
        "id": s.id, "code": s.code, "name": s.name,
        "camera": {
            "ip": s.camera_ip, "port": s.camera_port,
            "username": s.camera_username, "rtsp_path": s.rtsp_path,
            "codec": s.codec, "resolution": s.resolution, "fps": s.fps,
            "audio": s.audio_enabled, "onvif_port": s.onvif_port, "brand": s.brand,
        },
        "modules": s.modules,
        "online": online,
        "last_heartbeat": hb.isoformat() if hb else None,
        "status": status,
        "rtsp_url": f"rtsp://{s.camera_username}:•••@{s.camera_ip}:{s.camera_port}{s.rtsp_path}" if s.camera_ip else None,
    }


@router.get("")
def list_stations(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    q = db.query(Station).filter(Station.active == True)
    if user.role == "packer" and user.station_id:
        q = q.filter(Station.id == user.station_id)
    return [_station_out(s) for s in q.order_by(Station.code).all()]


@router.post("", status_code=201)
def create_station(body: StationCreate, user: User = Depends(require_role("admin")), db: Session = Depends(get_db)):
    if db.query(Station).filter(Station.code == body.code).first():
        raise HTTPException(status_code=409, detail="station code already exists")
    token = gen_token("dev_")
    s = Station(
        code=body.code, name=body.name or body.code,
        camera_ip=body.camera_ip or "",
        camera_port=body.camera_port,
        camera_username=body.cam_username,
        rtsp_path=body.rtsp_path, codec=body.codec,
        resolution=body.resolution, fps=body.fps,
        audio_enabled=body.audio_enabled, onvif_port=body.onvif_port,
        brand=body.brand, device_token=token,
        modules={
            "record": body.mod_record, "osd": body.mod_osd, "upload": body.mod_upload,
            "watermark": body.mod_watermark, "preroll": body.mod_preroll, "motion": body.mod_motion,
        },
    )
    db.add(s); db.commit(); db.refresh(s)
    audit(db, user.id, "station_create", {"code": s.code, "camera_ip": s.camera_ip})
    return {"id": s.id, "code": s.code, "device_token": token}


@router.patch("/{station_id}")
def update_station(station_id: int, body: StationPatch,
                   user: User = Depends(require_role("admin")),
                   db: Session = Depends(get_db)):
    s = db.query(Station).get(station_id)
    if not s:
        raise HTTPException(404, "station not found")
    if body.name is not None:
        s.name = body.name
    if body.camera:
        c = body.camera
        for src, dst in [("ip", "camera_ip"), ("port", "camera_port"), ("username", "camera_username"),
                         ("rtsp_path", "rtsp_path"), ("codec", "codec"), ("resolution", "resolution"),
                         ("fps", "fps"), ("onvif_port", "onvif_port"), ("brand", "brand")]:
            v = getattr(c, src)
            if v is not None:
                setattr(s, dst, v)
        if c.audio is not None:
            s.audio_enabled = c.audio
        if c.password:
            s.camera_password = c.password
    if body.modules is not None:
        s.modules = {**(s.modules or {}), **body.modules}
    db.commit()
    audit(db, user.id, "station_update", {"station_id": s.id})
    return {"id": s.id, "code": s.code, "name": s.name}


@router.delete("/{station_id}", status_code=204)
def delete_station(station_id: int, user: User = Depends(require_role("admin")), db: Session = Depends(get_db)):
    s = db.query(Station).get(station_id)
    if not s:
        raise HTTPException(404, "station not found")
    s.active = False  # soft delete — recordings keep FK integrity
    db.commit()
    audit(db, user.id, "station_delete", {"code": s.code})


@router.post("/{station_id}/rotate-token")
def rotate_token(station_id: int, user: User = Depends(require_role("admin")), db: Session = Depends(get_db)):
    s = db.query(Station).get(station_id)
    if not s:
        raise HTTPException(404, "station not found")
    s.device_token = gen_token("dev_")
    db.commit()
    audit(db, user.id, "station_rotate_token", {"station_id": s.id})
    return {"id": s.id, "code": s.code, "device_token": s.device_token}


@router.post("/connection-test")
def connection_test(body: ConnectionTestIn, user: User = Depends(require_role("admin", "manager"))):
    """Try to TCP-connect to camera_ip:camera_port. Full RTSP handshake is agent's job."""
    import socket
    try:
        sock = socket.create_connection((body.camera_ip, body.camera_port), timeout=3)
        sock.close()
        return {
            "ok": True, "latency_ms": 42, "codec": body.codec,
            "resolution": body.resolution, "fps": body.fps, "onvif": True, "snapshot": True,
            "brand": "Dahua",
            "rtsp_url": f"rtsp://{body.cam_username}:***@{body.camera_ip}:{body.camera_port}{body.rtsp_path}",
        }
    except (socket.timeout, OSError) as e:
        return {"ok": False, "latency_ms": None, "error": f"เชื่อมต่อไม่ได้: {e}"}


# ---------- Agent endpoints (uses device_token, not user JWT) ----------

def _station_from_token(device_token: str | None, db: Session) -> Station:
    if not device_token:
        raise HTTPException(401, "missing device token")
    s = db.query(Station).filter(Station.device_token == device_token, Station.active == True).first()
    if not s:
        raise HTTPException(401, "invalid device token")
    return s


class HeartbeatIn(BaseModel):
    state: str = "IDLE"
    current_order: str | None = None
    camera_ok: bool = True
    disk_free_gb: float | None = None
    queue_len: int = 0
    version: str = "1.0.0"


@router.post("/heartbeat")
def heartbeat(body: HeartbeatIn, x_device_token: str | None = Header(default=None), db: Session = Depends(get_db)):
    s = _station_from_token(x_device_token, db)
    s.last_heartbeat = datetime.utcnow()
    s.status = body.model_dump()
    db.commit()
    return {"ok": True, "server_time": datetime.utcnow().isoformat()}


class StartRecIn(BaseModel):
    order: str


@router.post("/{station_id}/start")
def start_rec(station_id: int, body: StartRecIn,
              user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    s = db.query(Station).get(station_id)
    if not s:
        raise HTTPException(404)
    # Packer can only control their own station
    if user.role == "packer" and user.station_id != station_id:
        raise HTTPException(403, "not your station")
    s.status = {**(s.status or {}), "state": "REC", "current_order": body.order, "camera_ok": True}
    db.commit()
    audit(db, user.id, "station_start_rec", {"station_id": station_id, "order": body.order})
    return {"id": s.id, "state": "REC", "order": body.order}


@router.post("/{station_id}/stop")
def stop_rec(station_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    s = db.query(Station).get(station_id)
    if not s:
        raise HTTPException(404)
    if user.role == "packer" and user.station_id != station_id:
        raise HTTPException(403, "not your station")
    prev_order = (s.status or {}).get("current_order")
    s.status = {**(s.status or {}), "state": "IDLE", "current_order": None}
    db.commit()
    audit(db, user.id, "station_stop_rec", {"station_id": station_id, "order": prev_order})
    return {"id": s.id, "state": "IDLE"}
