from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from ..database import get_db
from ..models.setting import Setting
from ..models.user import User
from ..core.security import require_role, get_current_user
from ..core.storage import disk_free_gb
from ..config import settings as app_settings

router = APIRouter(prefix="/settings", tags=["settings"])

DEFAULTS = {
    "camera": {"framerate": 15, "resolution": "1920x1080", "codec": "H.264", "bitrate_kbps": 2500},
    "osd": {"enabled": True, "position": "bl", "font_size": 22, "bg_opacity": 55,
            "date_format": "YYYY-MM-DD HH:mm:ss", "order_prefix": "ORDER",
            "show_user": False, "show_station": True},
    "scan": {"preroll_s": 4, "auto_stop_s": 600, "require_badge": True},
    "storage": {"hot_days": 30, "total_days": 90, "enabled": True, "archive_delete_check": True},
    "retention": {"enabled": True, "hot_days": 30, "total_days": 90, "min_total_days": 30},
    "updates": {"default_rollout": 25, "trial_hours": 24, "halt_after_failures": 2,
                "require_signature": True, "public_key": "", "update_window": "any", "update_hours": "22:00-06:00"},
    "integrations": {"wms_webhook": "", "wms_token": "", "erp_webhook": "",
                     "order_lookup_api": "", "ldap_enabled": False, "ldap_server": "",
                     "ldap_base_dn": "", "api_tokens": ""},
    "audit": {"retention_days": 365, "default_hold_days": 0, "export_enabled": False, "export_bucket": ""},
    "branding": {"company_name": "บริษัทของคุณ จำกัด", "logo_url": "", "watermark": False,
                 "language": "th", "timezone": "Asia/Bangkok", "support_email": "support@company.co.th"},
}


def _get_all(db: Session) -> dict:
    rows = {s.section: s.value for s in db.query(Setting).all()}
    out = {}
    for k, default in DEFAULTS.items():
        out[k] = {**default, **(rows.get(k) or {})}
    return out


@router.get("")
def get_settings(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return _get_all(db)


@router.patch("")
def patch_settings(body: dict, user: User = Depends(require_role("admin")), db: Session = Depends(get_db)):
    for section, value in body.items():
        if section not in DEFAULTS:
            continue
        row = db.query(Setting).get(section)
        if row:
            row.value = {**(row.value or {}), **(value or {})}
        else:
            db.add(Setting(section=section, value=value or {}))
    db.commit()
    return _get_all(db)


@router.post("/reset")
def reset_section(section: str, user: User = Depends(require_role("admin")), db: Session = Depends(get_db)):
    row = db.query(Setting).get(section)
    if row:
        db.delete(row); db.commit()
    return _get_all(db)


@router.get("/retention")
def get_retention(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    all_settings = _get_all(db)
    r = all_settings["retention"]
    return {
        "policy": r,
        "min_total_days": r["min_total_days"],
        "tiers": {"hot": {"clips": 0, "gb": 0}, "archive": {"clips": 0, "gb": 0}},
        "disk": {"hot": {"free_gb": disk_free_gb(app_settings.storage_root)},
                 "archive": {"free_gb": disk_free_gb(app_settings.storage_root)}},
    }
