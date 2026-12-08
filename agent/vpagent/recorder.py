"""FFmpeg-based RTSP recorder with OSD overlay.

Spawns ffmpeg as a subprocess. Writes H.264 MP4 to local buffer.
OSD = order code + timestamp + station code, burned-in.
"""
import subprocess
import threading
import time
import signal
import os
from pathlib import Path
from datetime import datetime
from .config import AgentConfig


class Recorder:
    def __init__(self, cfg: AgentConfig):
        self.cfg = cfg
        self.proc: subprocess.Popen | None = None
        self.current_file: Path | None = None
        self.started_at: datetime | None = None
        self.order_code: str | None = None
        self._lock = threading.Lock()

    def is_recording(self) -> bool:
        with self._lock:
            return self.proc is not None and self.proc.poll() is None

    def start(self, order_code: str, user_full_name: str = "") -> Path:
        with self._lock:
            if self.proc and self.proc.poll() is None:
                raise RuntimeError("already recording")
            self.order_code = order_code
            self.started_at = datetime.utcnow()
            Path(self.cfg.local_buffer).mkdir(parents=True, exist_ok=True)
            safe = "".join(c for c in order_code if c.isalnum() or c in "-_") or "unknown"
            stamp = self.started_at.strftime("%Y%m%d_%H%M%S")
            self.current_file = Path(self.cfg.local_buffer) / f"{stamp}_{safe}.mp4"

            # Build OSD text for ffmpeg drawtext — escape colons and backslashes
            osd_order = f"ORDER {order_code}"
            osd_station = self.cfg.station_code
            # drawtext expression for live clock
            # We bake a static label (order + station) + localtime timestamp
            drawtext_label = (
                f"drawtext=fontfile=/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf:"
                f"text='{osd_order}  |  {osd_station}':"
                f"x=12:y=h-th-12:fontcolor=white:fontsize=22:box=1:boxcolor=black@0.55:boxborderw=6"
            )
            drawtext_time = (
                f"drawtext=fontfile=/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf:"
                f"text='%{{localtime\\:%Y-%m-%d %H\\\\:%M\\\\:%S}}':"
                f"x=12:y=12:fontcolor=white:fontsize=20:box=1:boxcolor=black@0.55:boxborderw=6"
            )

            cmd = [
                "ffmpeg", "-nostdin", "-y",
                "-rtsp_transport", "tcp",
                "-i", self.cfg.rtsp_url,
                "-vf", f"{drawtext_label},{drawtext_time}",
                "-c:v", "libx264", "-preset", "veryfast", "-tune", "zerolatency",
                "-pix_fmt", "yuv420p",
                "-r", str(self.cfg.fps),
                "-g", str(self.cfg.fps * 2),
                "-f", "mp4", "-movflags", "+faststart",
                "-an",  # drop audio by default
                str(self.current_file),
            ]
            self.proc = subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
            return self.current_file

    def stop(self) -> tuple[Path, int] | None:
        """Returns (file, duration_s) or None."""
        with self._lock:
            if not self.proc or self.proc.poll() is not None:
                self.proc = None
                return None
            try:
                self.proc.send_signal(signal.SIGINT)  # graceful — writes MP4 moov atom
                self.proc.wait(timeout=10)
            except subprocess.TimeoutExpired:
                self.proc.kill()
                self.proc.wait()
            file = self.current_file
            dur = int((datetime.utcnow() - self.started_at).total_seconds()) if self.started_at else 0
            self.proc = None
            return file, dur

    def shutdown(self):
        if self.is_recording():
            self.stop()
