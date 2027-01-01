"""Survey photo inbox. Sits behind Cloudflare Access; every request must carry a valid Access JWT."""
import base64
import hashlib
import hmac
import io
import json
import logging
import math
import os
import re
import secrets
import shutil
import threading
import time
import urllib.request
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit

import jwt
from PIL import Image, ImageOps

log = logging.getLogger("survey")

STATIC_DIR = Path(__file__).parent / "static"
STATIC = {  # fixed table: request paths are never turned into file paths
    "/": ("index.html", "text/html; charset=utf-8"),
    "/app.js": ("app.js", "text/javascript; charset=utf-8"),
    "/heading.js": ("heading.js", "text/javascript; charset=utf-8"),
    "/style.css": ("style.css", "text/css; charset=utf-8"),
}
ID_RE = r"\d{8}T\d{6}Z-[0-9a-f]{8}"
MAX_UPLOAD = 15 * 1024 * 1024
MAX_PIXELS = 40_000_000
MAX_ITEMS = 3000
MIN_FREE_BYTES = 2 * 1024**3
TEAM_RE = re.compile(r"[a-z0-9-]+\.cloudflareaccess\.com")


class Rejected(Exception):
    def __init__(self, status, message):
        super().__init__(message)
        self.status, self.message = status, message


class AccessVerifier:
    """Validates Cf-Access-Jwt-Assertion. Fails closed when unconfigured or certs are unreachable."""

    REFETCH_SECONDS = 60
    MAX_AGE_SECONDS = 3600

    def __init__(self, team_domain, aud, fetch=None):
        team = (team_domain or "").strip().lower().removeprefix("https://").rstrip("/")
        self.aud = (aud or "").strip()
        self.configured = bool(TEAM_RE.fullmatch(team) and self.aud)
        self.issuer = f"https://{team}"
        self._fetch = fetch or self._fetch_certs
        self._keys, self._fetched, self._tried = {}, 0.0, None
        self._lock = threading.Lock()

    def _fetch_certs(self):
        with urllib.request.urlopen(f"{self.issuer}/cdn-cgi/access/certs", timeout=10) as res:
            return json.loads(res.read(1 << 20))

    def _key(self, kid):
        with self._lock:
            now = time.monotonic()
            stale = now - self._fetched > self.MAX_AGE_SECONDS
            if (stale or kid not in self._keys) and (self._tried is None or now - self._tried >= self.REFETCH_SECONDS):
                self._tried = now
                try:
                    keys = {}
                    for jwk in self._fetch()["keys"]:
                        if jwk.get("kty") == "RSA" and jwk.get("kid"):
                            keys[jwk["kid"]] = jwt.PyJWK(jwk, algorithm="RS256").key
                    self._keys, self._fetched = keys, now
                except Exception as exc:  # keep the old keys; an unknown kid is still refused
                    log.warning("could not fetch Access certs: %s", type(exc).__name__)
            return self._keys.get(kid)

    def verify(self, token):
        if not self.configured:
            raise Rejected(503, "Cloudflare Access is not configured")
        if not token or len(token) > 8192:
            raise Rejected(401, "sign-in required")
        try:
            header = jwt.get_unverified_header(token)
            kid = header.get("kid")
            if header.get("alg") != "RS256" or not isinstance(kid, str):
                raise Rejected(401, "sign-in required")
            key = self._key(kid)
            if key is None:
                raise Rejected(401, "sign-in required")
            return jwt.decode(token, key, algorithms=["RS256"], audience=self.aud, issuer=self.issuer,
                              leeway=30, options={"require": ["exp", "iss", "aud"]})
        except jwt.PyJWTError:
            raise Rejected(401, "sign-in required") from None


def _number(value, low, high):
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    return value if math.isfinite(value) and low <= value <= high else None


def _choice(value, allowed):
    return value if value in allowed else None


def _iso_time(value):
    if not isinstance(value, str) or len(value) > 40:
        return None
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
    return value if parsed.tzinfo else None


HEADING_SOURCES = ("android-absolute", "ios-calibrated", "ios-compass-raw", "none")


def clean_meta(raw):
    """Keep only known fields of the right type and range."""
    if not isinstance(raw, dict):
        raise Rejected(400, "bad metadata")
    client_id = raw.get("client_id")
    if not isinstance(client_id, str) or not re.fullmatch(r"[0-9a-zA-Z-]{8,64}", client_id):
        raise Rejected(400, "bad client_id")
    note = raw.get("note")
    note = "".join(c for c in note if c.isprintable() or c == "\n")[:1000] if isinstance(note, str) else ""
    orientation = raw.get("orientation_raw")
    orientation = orientation if isinstance(orientation, dict) else {}
    meta = {
        "client_id": client_id,
        "time": _iso_time(raw.get("time")),
        "note": note,
        "capture_method": _choice(raw.get("capture_method"), ("viewfinder", "file")),
        "lat": _number(raw.get("lat"), -90, 90),
        "lon": _number(raw.get("lon"), -180, 180),
        "accuracy_m": _number(raw.get("accuracy_m"), 0, 1e7),
        "position_age_s": _number(raw.get("position_age_s"), 0, 1e7),
        "altitude_m": _number(raw.get("altitude_m"), -1000, 20000),
        "heading": _number(raw.get("heading"), 0, 360),
        "heading_reference": "magnetic",
        "heading_source": _choice(raw.get("heading_source"), HEADING_SOURCES) or "none",
        "heading_trust": _choice(raw.get("heading_trust"), ("good", "low", "none")) or "none",
        "heading_accuracy_deg": _number(raw.get("heading_accuracy_deg"), 0, 360),
        "pitch_deg": _number(raw.get("pitch_deg"), -90, 90),
        "screen_angle": _number(raw.get("screen_angle"), -360, 360),
        "orientation_raw": {k: _number(orientation.get(k), -1000, 1e7)
                            for k in ("alpha", "beta", "gamma", "compass", "offset", "offset_age_s", "age_s")},
        "file_modified": _iso_time(raw.get("file_modified")),
    }
    if meta["heading"] is None:
        meta["heading_source"], meta["heading_trust"] = "none", "none"
    return meta


class Inbox:
    def __init__(self, root):
        self.inbox = Path(root) / "inbox"
        self.thumbs = Path(root) / "thumbs"
        for d in (self.inbox, self.thumbs):
            d.mkdir(mode=0o750, parents=True, exist_ok=True)
        self.lock = threading.Lock()
        self.decode_lock = threading.Semaphore(2)  # bounds memory use

    @staticmethod
    def _write(path, data):
        tmp = path.with_name(f".{path.name}.tmp")
        with open(tmp, "wb") as f:
            os.fchmod(f.fileno(), 0o640)
            f.write(data)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, path)

    def records(self):
        for path in sorted(self.inbox.glob("*.json"), reverse=True):
            if not re.fullmatch(ID_RE, path.stem):
                continue
            try:
                yield json.loads(path.read_text())
            except (OSError, ValueError):
                log.warning("unreadable sidecar %s", path.name)

    def _decode(self, data):
        if not data.startswith(b"\xff\xd8\xff"):
            raise Rejected(415, "not a JPEG")
        try:
            with self.decode_lock, Image.open(io.BytesIO(data), formats=["JPEG"]) as img:
                width, height = img.size
                if width * height > MAX_PIXELS:
                    raise Rejected(413, "image too large")
                img.load()  # full decode: truncated or corrupt data fails here
                thumb = ImageOps.exif_transpose(img)
                thumb.thumbnail((320, 320))
                out = io.BytesIO()
                thumb.convert("RGB").save(out, "JPEG", quality=70)
        except Rejected:
            raise
        except Exception:
            raise Rejected(415, "not a valid JPEG") from None
        return width, height, out.getvalue()

    def add(self, data, meta):
        width, height, thumb = self._decode(data)
        with self.lock:
            count = 0
            for record in self.records():
                count += 1
                if record.get("client_id") == meta["client_id"]:  # retry of a stored upload
                    return record["id"], False
            if count >= MAX_ITEMS or shutil.disk_usage(self.inbox).free < MIN_FREE_BYTES:
                raise Rejected(507, "inbox full")
            now = datetime.now(timezone.utc)
            item_id = f"{now:%Y%m%dT%H%M%SZ}-{secrets.token_hex(4)}"
            record = {"id": item_id, "status": "new", "received_at": now.isoformat(timespec="seconds"),
                      **meta, "width": width, "height": height, "bytes": len(data)}
            self._write(self.inbox / f"{item_id}.jpg", data)
            self._write(self.thumbs / f"{item_id}.jpg", thumb)
            # The sidecar goes last: a reader can treat its presence as "complete".
            self._write(self.inbox / f"{item_id}.json", json.dumps(record, indent=1, ensure_ascii=False).encode())
            return item_id, True

    def delete(self, item_id):
        with self.lock:
            sidecar = self.inbox / f"{item_id}.json"
            if not sidecar.is_file():
                raise Rejected(404, "not found")
            sidecar.unlink()
            (self.inbox / f"{item_id}.jpg").unlink(missing_ok=True)
            (self.thumbs / f"{item_id}.jpg").unlink(missing_ok=True)


class Server(ThreadingHTTPServer):
    daemon_threads = True

    def __init__(self, address, verifier, inbox):
        super().__init__(address, Handler)
        self.verifier, self.inbox = verifier, inbox
        self.csrf_key = secrets.token_bytes(32)  # the page refetches its token, so restarts are fine
        self._slots = threading.BoundedSemaphore(24)

    def process_request(self, request, client_address):
        if not self._slots.acquire(blocking=False):
            self.shutdown_request(request)
            return
        super().process_request(request, client_address)

    def process_request_thread(self, request, client_address):
        try:
            super().process_request_thread(request, client_address)
        finally:
            self._slots.release()

    def csrf_token(self, claims):
        who = str(claims.get("sub") or claims.get("email") or claims.get("common_name") or "")
        return hmac.new(self.csrf_key, who.encode(), hashlib.sha256).hexdigest()


class Handler(BaseHTTPRequestHandler):
    timeout = 60
    server_version = "survey"
    sys_version = ""

    def log_message(self, fmt, *args):
        log.info("%s", fmt % args)

    def _send(self, status, body=b"", content_type="application/json", cache="no-store"):
        self.send_response(status)
        headers = {
            "Content-Type": content_type,
            "Content-Length": str(len(body)),
            "Cache-Control": cache,
            "X-Content-Type-Options": "nosniff",
            "X-Frame-Options": "DENY",
            "Referrer-Policy": "no-referrer",
            "Strict-Transport-Security": "max-age=31536000",
            "Cross-Origin-Resource-Policy": "same-origin",
            "Content-Security-Policy": "default-src 'none'; script-src 'self'; style-src 'self'; connect-src 'self'; "
                                       "img-src 'self' blob:; media-src 'self' blob:; frame-ancestors 'none'; "
                                       "base-uri 'none'; form-action 'none'",
            "Permissions-Policy": "camera=(self), geolocation=(self), accelerometer=(self), gyroscope=(self), "
                                  "magnetometer=(self), microphone=()",
        }
        for name, value in headers.items():
            self.send_header(name, value)
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    def _json(self, status, obj):
        self._send(status, json.dumps(obj).encode())

    def _handle(self, route):
        try:
            claims = self.server.verifier.verify(self.headers.get("Cf-Access-Jwt-Assertion"))
            route(urlsplit(self.path).path, claims)
        except Rejected as exc:
            self._json(exc.status, {"error": exc.message})
        except (ConnectionError, TimeoutError):
            pass
        except Exception:
            log.exception("request failed")
            self._json(500, {"error": "server error"})

    def do_GET(self):
        self._handle(self._get)

    def do_HEAD(self):
        self._handle(self._get)

    def do_POST(self):
        self._handle(self._post)

    def do_DELETE(self):
        self._handle(self._delete)

    def _get(self, path, claims):
        inbox = self.server.inbox
        if path in STATIC:
            name, content_type = STATIC[path]
            return self._send(200, (STATIC_DIR / name).read_bytes(), content_type)
        if path == "/api/session":
            return self._json(200, {"csrf": self.server.csrf_token(claims)})
        if path == "/api/photos":
            fields = ("id", "status", "note", "time", "received_at", "lat", "lon", "accuracy_m",
                      "heading", "heading_trust", "width", "height")
            items = []
            for record in inbox.records():
                items.append({k: record.get(k) for k in fields})
                if len(items) == 50:
                    break
            return self._json(200, {"items": items})
        match = re.fullmatch(rf"/(photos|thumbs)/({ID_RE})\.jpg", path)
        if match:
            folder = inbox.inbox if match[1] == "photos" else inbox.thumbs
            try:
                body = (folder / f"{match[2]}.jpg").read_bytes()
            except FileNotFoundError:
                raise Rejected(404, "not found") from None
            return self._send(200, body, "image/jpeg", cache="private, max-age=3600")
        raise Rejected(404, "not found")

    def _check_csrf(self, claims):
        origin = self.headers.get("Origin")
        if not origin or urlsplit(origin).netloc.lower() != (self.headers.get("Host") or "").lower():
            raise Rejected(403, "bad origin")
        if self.headers.get("Sec-Fetch-Site") not in (None, "same-origin"):
            raise Rejected(403, "bad origin")
        sent = (self.headers.get("X-CSRF-Token") or "").encode("latin-1")
        if not hmac.compare_digest(sent, self.server.csrf_token(claims).encode()):
            raise Rejected(403, "bad csrf token")

    def _post(self, path, claims):
        self._check_csrf(claims)
        if path != "/api/photos":
            raise Rejected(404, "not found")
        if self.headers.get("Content-Type") != "image/jpeg":
            raise Rejected(415, "not a JPEG")
        length = self.headers.get("Content-Length", "")
        if not re.fullmatch(r"\d{1,10}", length):
            raise Rejected(411, "length required")
        if int(length) > MAX_UPLOAD:
            raise Rejected(413, "upload too large")
        try:
            raw = json.loads(base64.b64decode(self.headers.get("X-Meta", ""), validate=True))
        except (ValueError, RecursionError):
            raise Rejected(400, "bad metadata") from None
        meta = clean_meta(raw)
        data = self.rfile.read(int(length))
        if len(data) != int(length):
            raise Rejected(400, "incomplete upload")
        item_id, created = self.server.inbox.add(data, meta)
        self._json(201 if created else 200, {"id": item_id})

    def _delete(self, path, claims):
        self._check_csrf(claims)
        match = re.fullmatch(rf"/api/photos/({ID_RE})", path)
        if not match:
            raise Rejected(404, "not found")
        self.server.inbox.delete(match[1])
        self._json(200, {"deleted": match[1]})


def main():
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    os.umask(0o027)
    verifier = AccessVerifier(os.environ.get("CF_TEAM_DOMAIN"), os.environ.get("CF_ACCESS_AUD"))
    if not verifier.configured:
        log.warning("CF_TEAM_DOMAIN / CF_ACCESS_AUD not set: refusing every request")
    server = Server(("0.0.0.0", int(os.environ.get("PORT", "8080"))), verifier,
                    Inbox(os.environ.get("DATA_DIR", "/data")))
    server.serve_forever()


if __name__ == "__main__":
    main()
