from sqlalchemy import String, JSON
from sqlalchemy.orm import Mapped, mapped_column
from ..database import Base


class Setting(Base):
    """Key-value settings. One row per section (camera, osd, scan, storage, ...)."""
    __tablename__ = "settings"

    section: Mapped[str] = mapped_column(String(64), primary_key=True)
    value: Mapped[dict] = mapped_column(JSON, default=dict)
