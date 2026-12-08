from datetime import datetime
from sqlalchemy import String, Integer, Boolean, DateTime, ForeignKey, BigInteger
from sqlalchemy.orm import Mapped, mapped_column
from ..database import Base


class Recording(Base):
    __tablename__ = "recordings"

    id: Mapped[int] = mapped_column(primary_key=True)
    order_code: Mapped[str] = mapped_column(String(64), index=True)
    part: Mapped[int] = mapped_column(Integer, default=1)

    station_id: Mapped[int] = mapped_column(ForeignKey("stations.id"), index=True)
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True, index=True)

    started_at: Mapped[datetime] = mapped_column(DateTime, index=True)
    duration_s: Mapped[int] = mapped_column(Integer, default=0)
    size_bytes: Mapped[int] = mapped_column(BigInteger, default=0)

    # File location (relative to storage_root)
    file_path: Mapped[str] = mapped_column(String(512))
    tier: Mapped[str] = mapped_column(String(16), default="hot", index=True)  # hot | archive
    status: Mapped[str] = mapped_column(String(16), default="ready")  # uploading | ready | failed
    stop_reason: Mapped[str] = mapped_column(String(32), default="scan")

    legal_hold: Mapped[bool] = mapped_column(Boolean, default=False)
    uploaded_bytes: Mapped[int] = mapped_column(BigInteger, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
