from datetime import datetime
from sqlalchemy import String, Integer, Boolean, DateTime, JSON, Text
from sqlalchemy.orm import Mapped, mapped_column
from ..database import Base


class Station(Base):
    __tablename__ = "stations"

    id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[str] = mapped_column(String(32), unique=True, index=True)  # PK-01
    name: Mapped[str] = mapped_column(String(128))

    # Camera config
    camera_ip: Mapped[str] = mapped_column(String(64), default="")
    camera_port: Mapped[int] = mapped_column(Integer, default=554)
    camera_username: Mapped[str] = mapped_column(String(64), default="admin")
    camera_password: Mapped[str] = mapped_column(String(128), default="")
    rtsp_path: Mapped[str] = mapped_column(String(255), default="/cam/realmonitor?channel=1&subtype=0")
    codec: Mapped[str] = mapped_column(String(16), default="H.264")
    resolution: Mapped[str] = mapped_column(String(16), default="1920x1080")
    fps: Mapped[int] = mapped_column(Integer, default=15)
    audio_enabled: Mapped[bool] = mapped_column(Boolean, default=False)
    onvif_port: Mapped[int] = mapped_column(Integer, default=80)
    brand: Mapped[str] = mapped_column(String(32), default="Dahua")

    # Modules
    modules: Mapped[dict] = mapped_column(JSON, default=lambda: {
        "record": True, "osd": True, "upload": True,
        "watermark": False, "preroll": True, "motion": False
    })

    # Agent connection
    device_token: Mapped[str] = mapped_column(String(128), unique=True, index=True)
    last_heartbeat: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    # Reported status (JSON: state, current_order, camera_ok, disk_free_gb, queue_len, version)
    status: Mapped[dict] = mapped_column(JSON, default=dict)

    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    active: Mapped[bool] = mapped_column(Boolean, default=True)
