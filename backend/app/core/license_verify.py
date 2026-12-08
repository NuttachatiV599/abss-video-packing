"""License key verification — matches the signing scheme used by license-gen.html.

Key format: VPL-<b64_payload>-<b64_signature>
  payload = JSON { customer, order_no, max_stations, expires_at, features, nonce }
  signature = HMAC(master_secret, payload) truncated base64
"""
import base64
import hashlib
import hmac
import json
from typing import Optional
from .._utils import dt_utc
from datetime import datetime


def _b64decode(s: str) -> bytes:
    s = s.replace("-", "+").replace("_", "/")
    # pad
    s += "=" * (-len(s) % 4)
    return base64.b64decode(s)


def _sign(master_secret: str, payload_raw: str) -> str:
    sig = hmac.new(master_secret.encode(), payload_raw.encode(), hashlib.sha256).digest()
    return base64.urlsafe_b64encode(sig).decode().rstrip("=")


def verify_license(key: str, master_secret: str) -> Optional[dict]:
    """Return payload dict if valid, None otherwise."""
    if not key or not key.startswith("VPL-"):
        return None
    try:
        parts = key[4:].split("-")
        if len(parts) < 2:
            return None
        sig = parts[-1]
        payload_b64 = "-".join(parts[:-1])
        payload_raw = _b64decode(payload_b64).decode("utf-8")
        expected = _sign(master_secret, payload_raw)
        if not hmac.compare_digest(sig, expected):
            return None
        data = json.loads(payload_raw)
        # expiry check
        if data.get("expires_at"):
            exp = datetime.fromisoformat(str(data["expires_at"]).replace("Z", "+00:00"))
            if exp.replace(tzinfo=None) < datetime.utcnow():
                return None
        return data
    except Exception:
        return None


def fingerprint(key: str) -> str:
    return hashlib.sha256(key.encode()).hexdigest()[:32]
