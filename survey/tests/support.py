import io
import json
import sys
import tempfile
import threading
import time
from pathlib import Path

import jwt
from cryptography.hazmat.primitives.asymmetric import rsa
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "app"))
import server  # noqa: E402

TEAM, AUD = "test-team.cloudflareaccess.com", "a" * 64
KEY = rsa.generate_private_key(public_exponent=65537, key_size=2048)


def jwks():
    jwk = json.loads(jwt.algorithms.RSAAlgorithm.to_jwk(KEY.public_key()))
    return {"keys": [{**jwk, "kid": "k1", "alg": "RS256", "use": "sig"}]}


def token(key=KEY, kid="k1", **changes):
    claims = {"aud": [AUD], "iss": f"https://{TEAM}", "exp": time.time() + 600, "sub": "tester"}
    claims.update(changes)
    return jwt.encode({k: v for k, v in claims.items() if v is not None}, key, "RS256", headers={"kid": kid})


def jpeg(size=(640, 480)):
    out = io.BytesIO()
    Image.new("RGB", size, (120, 80, 60)).save(out, "JPEG")
    return out.getvalue()


def start(team=TEAM, aud=AUD, host="127.0.0.1", data=None):
    data = data or tempfile.mkdtemp()
    srv = server.Server((host, 0), server.AccessVerifier(team, aud, fetch=jwks), server.Inbox(data))
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv, Path(data)
