from datetime import datetime
from sqlalchemy import String, Integer, DateTime, JSON, Text
from sqlalchemy.orm import Mapped, mapped_column
from ..database import Base


class License(Base):
    """One active license at a time. Older rows kept for audit."""
    __tablename__ = "licenses"

    id: Mapped[int] = mapped_column(primary_key=True)
    key_fingerprint: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    customer: Mapped[str] = mapped_column(String(255))
    order_no: Mapped[str] = mapped_column(String(64), default="")
    max_stations: Mapped[int] = mapped_column(Integer, default=5)
    expires_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    features: Mapped[dict] = mapped_column(JSON, default=dict)
    raw_key: Mapped[str] = mapped_column(Text)
    activated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    active: Mapped[bool] = mapped_column(default=True, index=True)
