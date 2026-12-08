"""Centralized configuration — all tunables come from environment variables."""
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_prefix="VP_", extra="ignore")

    # Database — accept either VP_DB_URL (local) or DATABASE_URL (Render/Railway convention)
    db_url: str = "postgresql+psycopg2://vp:vp@postgres:5432/videopacking"

    def __init__(self, **kwargs):
        # Render provides DATABASE_URL as postgres:// — convert to SQLAlchemy format
        import os
        if "db_url" not in kwargs and os.environ.get("DATABASE_URL"):
            url = os.environ["DATABASE_URL"]
            if url.startswith("postgres://"):
                url = url.replace("postgres://", "postgresql+psycopg2://", 1)
            elif url.startswith("postgresql://") and "+psycopg2" not in url:
                url = url.replace("postgresql://", "postgresql+psycopg2://", 1)
            kwargs["db_url"] = url
        super().__init__(**kwargs)

    # Security
    secret_key: str = "change-me-in-production-at-least-32-chars"
    access_token_expire_minutes: int = 60 * 24  # 1 day
    jwt_algorithm: str = "HS256"

    # Storage
    storage_root: str = "/data/storage"
    hot_dir: str = "hot"      # subdir under storage_root
    archive_dir: str = "archive"

    # License (Master key used by license-gen; backend only verifies signed keys)
    license_master_secret: str = "VP-MASTER-2026-ABSS-COLTD"

    # CORS
    cors_origins: str = "*"

    # Admin seed (first run)
    admin_email: str = "admin@abss.co.th"
    admin_password: str = "admin123"

    # App
    app_title: str = "Video Packing Record API"
    version: str = "1.0.0"


settings = Settings()
