"""Report station status to backend every N seconds."""
import time
import logging
import threading
import shutil
import requests
from .config import AgentConfig
from .recorder import Recorder
from .uploader import Uploader

log = logging.getLogger("heartbeat")


class Heartbeat:
    def __init__(self, cfg: AgentConfig, recorder: Recorder, uploader: Uploader):
        self.cfg = cfg
        self.recorder = recorder
        self.uploader = uploader
        self._stop = threading.Event()
        self._worker: threading.Thread | None = None
        self._camera_ok = True

    def set_camera_ok(self, ok: bool):
        self._camera_ok = ok

    def start(self):
        if self._worker:
            return
        self._worker = threading.Thread(target=self._run, daemon=True)
        self._worker.start()

    def stop(self):
        self._stop.set()

    def _run(self):
        while not self._stop.wait(self.cfg.heartbeat_s):
            try:
                self._send()
            except Exception as e:
                log.warning("heartbeat failed: %s", e)

    def _send(self):
        du = shutil.disk_usage(self.cfg.local_buffer)
        payload = {
            "state": "REC" if self.recorder.is_recording() else "IDLE",
            "current_order": self.recorder.order_code if self.recorder.is_recording() else None,
            "camera_ok": self._camera_ok,
            "disk_free_gb": round(du.free / (1024 ** 3), 1),
            "queue_len": self.uploader.queue_len(),
            "version": self.cfg.version,
        }
        r = requests.post(
            self.cfg.server_url.rstrip("/") + "/api/stations/heartbeat",
            headers={"X-Device-Token": self.cfg.device_token},
            json=payload, timeout=10,
        )
        r.raise_for_status()
