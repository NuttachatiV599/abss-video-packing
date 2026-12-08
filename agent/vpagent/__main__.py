"""Entry point — reads client.json, runs recorder + uploader + heartbeat.

Control the agent via a tiny HTTP interface on :7001 (localhost) so the
station UI (Chrome Kiosk) can POST /start and /stop.
"""
import logging
import signal
import sys
import threading
from datetime import datetime
from http.server import HTTPServer, BaseHTTPRequestHandler
import json

from .config import load
from .recorder import Recorder
from .uploader import Uploader
from .heartbeat import Heartbeat

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
log = logging.getLogger("vpagent")

cfg = load()
recorder = Recorder(cfg)
uploader = Uploader(cfg)
heartbeat = Heartbeat(cfg, recorder, uploader)


class Ctl(BaseHTTPRequestHandler):
    def log_message(self, *_): pass

    def _json(self, code, body):
        data = json.dumps(body).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Access-Control-Allow-Origin", "*")
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        if self.path == "/status":
            return self._json(200, {
                "state": "REC" if recorder.is_recording() else "IDLE",
                "order": recorder.order_code if recorder.is_recording() else None,
                "queue_len": uploader.queue_len(),
                "version": cfg.version,
            })
        self._json(404, {"detail": "not found"})

    def do_POST(self):
        length = int(self.headers.get("Content-Length") or 0)
        try:
            body = json.loads(self.rfile.read(length) or b"{}")
        except json.JSONDecodeError:
            body = {}
        if self.path == "/start":
            try:
                order = body.get("order", "").strip()
                if not order:
                    return self._json(400, {"detail": "order required"})
                file = recorder.start(order)
                return self._json(200, {"ok": True, "file": str(file), "started_at": recorder.started_at.isoformat()})
            except Exception as e:
                return self._json(400, {"detail": str(e)})
        if self.path == "/stop":
            res = recorder.stop()
            if res is None:
                return self._json(200, {"ok": False, "detail": "not recording"})
            file, dur = res
            uploader.enqueue(file, recorder.order_code, recorder.started_at, dur,
                             stop_reason=body.get("reason", "scan"),
                             badge_code=body.get("badge_code"))
            return self._json(200, {"ok": True, "file": str(file), "duration_s": dur})
        self._json(404, {"detail": "not found"})


def shutdown(*_):
    log.info("Shutting down…")
    try:
        recorder.shutdown()
    finally:
        uploader.stop()
        heartbeat.stop()
    sys.exit(0)


signal.signal(signal.SIGTERM, shutdown)
signal.signal(signal.SIGINT, shutdown)

uploader.start()
heartbeat.start()
log.info("vpagent started · station=%s · server=%s", cfg.station_code, cfg.server_url)
HTTPServer(("0.0.0.0", 7001), Ctl).serve_forever()
