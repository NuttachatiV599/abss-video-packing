"""Upload buffered clips to backend, retry with exponential backoff."""
import time
import logging
import threading
from pathlib import Path
from datetime import datetime
import requests
from .config import AgentConfig

log = logging.getLogger("uploader")


class Uploader:
    def __init__(self, cfg: AgentConfig):
        self.cfg = cfg
        self.queue: list[dict] = []  # list of pending clips
        self._lock = threading.Lock()
        self._worker: threading.Thread | None = None
        self._stop = threading.Event()

    def enqueue(self, file: Path, order_code: str, started_at: datetime,
                duration_s: int, stop_reason: str = "scan", badge_code: str | None = None):
        with self._lock:
            self.queue.append({
                "file": str(file), "order_code": order_code,
                "started_at": started_at.isoformat(),
                "duration_s": duration_s, "stop_reason": stop_reason,
                "badge_code": badge_code,
                "attempts": 0,
            })
        log.info("Enqueued %s (%s)", file.name, order_code)

    def queue_len(self) -> int:
        with self._lock:
            return len(self.queue)

    def start(self):
        if self._worker:
            return
        self._worker = threading.Thread(target=self._run, daemon=True)
        self._worker.start()

    def stop(self):
        self._stop.set()

    def _run(self):
        while not self._stop.is_set():
            item = None
            with self._lock:
                if self.queue:
                    item = self.queue[0]
            if not item:
                time.sleep(2)
                continue
            try:
                self._upload_one(item)
                with self._lock:
                    self.queue.pop(0)
            except Exception as e:
                item["attempts"] += 1
                delay = min(60, 2 ** min(item["attempts"], 6))
                log.warning("Upload failed (attempt %d): %s — retry in %ds", item["attempts"], e, delay)
                time.sleep(delay)

    def _upload_one(self, item: dict):
        file = Path(item["file"])
        if not file.exists():
            log.warning("File gone, skipping: %s", file)
            return
        with file.open("rb") as f:
            files = {"file": (file.name, f, "video/mp4")}
            data = {
                "order_code": item["order_code"],
                "started_at": item["started_at"],
                "duration_s": str(item["duration_s"]),
                "stop_reason": item["stop_reason"],
            }
            if item.get("badge_code"):
                data["badge_code"] = item["badge_code"]
            r = requests.post(
                self.cfg.server_url.rstrip("/") + "/api/recordings/upload",
                headers={"X-Device-Token": self.cfg.device_token},
                data=data, files=files, timeout=600,
            )
        r.raise_for_status()
        log.info("Uploaded %s → %s", file.name, r.json())
        try:
            file.unlink()  # free local disk
        except OSError:
            pass
