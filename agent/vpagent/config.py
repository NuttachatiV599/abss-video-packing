"""Loads client.json — every station has its own copy with camera creds + token."""
import json
import os
from pathlib import Path
from dataclasses import dataclass

DEFAULT_PATH = Path(os.environ.get("VPAGENT_CONFIG", "/app/client.json"))


@dataclass
class AgentConfig:
    server_url: str              # e.g. "http://backend:8000"
    device_token: str            # from backend when station created
    station_code: str            # for logs

    # Camera
    rtsp_url: str                # rtsp://user:pass@ip:port/path
    camera_username: str = "admin"
    camera_password: str = ""
    codec: str = "H.264"
    resolution: str = "1920x1080"
    fps: int = 15

    # Local storage (pre-upload buffer)
    local_buffer: str = "/data/buffer"
    heartbeat_s: int = 10
    reconnect_s: int = 5

    # Behaviour
    preroll_s: int = 4
    auto_stop_s: int = 600
    version: str = "1.0.0"


def load(path: Path = DEFAULT_PATH) -> AgentConfig:
    if not path.exists():
        raise FileNotFoundError(f"client.json not found at {path}")
    data = json.loads(path.read_text())
    return AgentConfig(**data)
