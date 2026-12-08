"""First-run seed — create admin user + defaults if DB is empty."""
import logging
from sqlalchemy.orm import Session
from .models.user import User
from .models.setting import Setting
from .core.security import hash_password
from .config import settings
from .api.settings_api import DEFAULTS

log = logging.getLogger(__name__)


def run_seed(db: Session):
    # Default settings
    for section, value in DEFAULTS.items():
        if not db.query(Setting).get(section):
            db.add(Setting(section=section, value=value))
    db.commit()

    # Admin user
    if not db.query(User).filter(User.username == "admin").first():
        admin = User(
            username="admin",
            email=settings.admin_email.lower(),
            full_name="ผู้ดูแลระบบ",
            role="admin",
            active=True,
            password_hash=hash_password(settings.admin_password),
        )
        db.add(admin)
        db.commit()
        log.info("Seeded admin user: %s", settings.admin_email)
