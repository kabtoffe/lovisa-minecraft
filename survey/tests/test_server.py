import base64
import http.client
import json
import logging
import time
import unittest

import jwt
from cryptography.hazmat.primitives.asymmetric import rsa

import support
from support import jpeg, server, token

logging.disable(logging.CRITICAL)


class Base(unittest.TestCase):
    def setUp(self):
        self.srv, self.data = support.start()
        self.host = "127.0.0.1:%d" % self.srv.server_port

    def tearDown(self):
        self.srv.shutdown()
        self.srv.server_close()

    def request(self, method, path, body=None, headers=None, auth=True):
        headers = dict(headers or {})
        if auth:
            headers["Cf-Access-Jwt-Assertion"] = token() if auth is True else auth
        conn = http.client.HTTPConnection(self.host, timeout=10)
        conn.request(method, path, body, headers)
        res = conn.getresponse()
        out = res.status, res.read(), res.headers
        conn.close()
        return out

    def post_headers(self, **meta):
        csrf = json.loads(self.request("GET", "/api/session")[1])["csrf"]
        meta = {"client_id": "client-0001", "time": "2026-12-31T10:00:00.000Z", **meta}
        return {"Content-Type": "image/jpeg", "X-CSRF-Token": csrf, "Origin": "http://" + self.host,
                "X-Meta": base64.b64encode(json.dumps(meta).encode()).decode()}


class AuthTest(Base):
    PATHS = [("GET", "/"), ("GET", "/app.js"), ("GET", "/api/photos"), ("GET", "/api/session"),
             ("GET", "/photos/20260101T000000Z-00000000.jpg"), ("POST", "/api/photos"),
             ("DELETE", "/api/photos/20260101T000000Z-00000000"), ("HEAD", "/")]

    def test_every_route_needs_a_token(self):
        for method, path in self.PATHS:
            self.assertEqual(self.request(method, path, auth=False)[0], 401, (method, path))

    def test_email_header_alone_is_not_enough(self):
        status = self.request("GET", "/", auth=False,
                              headers={"Cf-Access-Authenticated-User-Email": "someone@example.com"})[0]
        self.assertEqual(status, 401)

    def test_bad_tokens(self):
        other = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        bad = {
            "other key": token(key=other),
            "unknown kid": token(kid="k2"),
            "expired": token(exp=time.time() - 120),
            "no expiry": token(exp=None),
            "wrong aud": token(aud=["b" * 64]),
            "no aud": token(aud=None),
            "wrong issuer": token(iss="https://evil.cloudflareaccess.com"),
            "no issuer": token(iss=None),
            "hmac": jwt.encode({"aud": support.AUD}, "x" * 40, "HS256", headers={"kid": "k1"}),
            "unsigned": jwt.encode({"aud": support.AUD}, "", "none", headers={"kid": "k1"}),
            "garbage": "not.a.jwt",
        }
        for name, value in bad.items():
            self.assertEqual(self.request("GET", "/", auth=value)[0], 401, name)
        self.assertEqual(self.request("GET", "/")[0], 200)

    def test_fails_closed_when_unconfigured_or_certs_unreachable(self):
        for team, aud in (("", ""), (support.TEAM, ""), ("", support.AUD), ("evil.example.com", support.AUD)):
            verifier = server.AccessVerifier(team, aud, fetch=support.jwks)
            with self.assertRaises(server.Rejected) as caught:
                verifier.verify(token())
            self.assertEqual(caught.exception.status, 503)

        def broken():
            raise OSError("offline")
        with self.assertRaises(server.Rejected) as caught:
            server.AccessVerifier(support.TEAM, support.AUD, fetch=broken).verify(token())
        self.assertEqual(caught.exception.status, 401)

    def test_certs_are_cached_and_refetch_is_limited(self):
        calls = []
        verifier = server.AccessVerifier(support.TEAM, support.AUD, fetch=lambda: calls.append(1) or support.jwks())
        verifier.verify(token())
        verifier.verify(token())
        for _ in range(5):
            with self.assertRaises(server.Rejected):
                verifier.verify(token(kid="nope"))
        self.assertEqual(len(calls), 1)


class UploadTest(Base):
    def test_round_trip(self):
        image = jpeg((4032, 3024))
        headers = self.post_headers(note="back of town hall", lat=60.4567, lon=26.2251, accuracy_m=5,
                                    heading=123.4, heading_source="android-absolute", heading_trust="good",
                                    capture_method="viewfinder", evil="x", orientation_raw={"alpha": 1, "junk": 2})
        status, body, _ = self.request("POST", "/api/photos", image, headers)
        self.assertEqual(status, 201, body)
        item = json.loads(body)["id"]
        jpg = self.data / "inbox" / f"{item}.jpg"
        record = json.loads((self.data / "inbox" / f"{item}.json").read_text())
        self.assertEqual(jpg.read_bytes(), image)
        self.assertEqual(jpg.stat().st_mode & 0o777, 0o640)
        self.assertEqual((record["status"], record["heading"], record["note"], record["width"]),
                         ("new", 123.4, "back of town hall", 4032))
        self.assertNotIn("evil", record)
        self.assertNotIn("junk", record["orientation_raw"])
        # A retry of the same shot is not stored twice.
        status, body, _ = self.request("POST", "/api/photos", image, headers)
        self.assertEqual((status, json.loads(body)["id"]), (200, item))
        listed = json.loads(self.request("GET", "/api/photos")[1])["items"]
        self.assertEqual([i["id"] for i in listed], [item])
        self.assertEqual(self.request("GET", f"/thumbs/{item}.jpg")[0], 200)
        self.assertEqual(self.request("GET", f"/photos/{item}.jpg")[1], image)
        self.assertEqual(self.request("DELETE", f"/api/photos/{item}", headers=headers)[0], 200)
        self.assertEqual(list((self.data / "inbox").iterdir()), [])
        self.assertEqual(list((self.data / "thumbs").iterdir()), [])

    def test_only_real_jpegs(self):
        headers = self.post_headers()
        image = jpeg()
        for bad in (b"", b"hello", b"\x89PNG\r\n\x1a\n", b"\xff\xd8\xff" + b"junk" * 100, image[:len(image) // 2]):
            self.assertEqual(self.request("POST", "/api/photos", bad, headers)[0], 415, bad[:8])
        self.assertEqual(list((self.data / "inbox").iterdir()), [])

    def test_size_limits(self):
        headers = self.post_headers()
        headers["Content-Length"] = str(server.MAX_UPLOAD + 1)
        self.assertEqual(self.request("POST", "/api/photos", b"", headers)[0], 413)
        self.assertEqual(self.request("POST", "/api/photos", jpeg((8000, 6000)), self.post_headers())[0], 413)

    def test_bad_values_are_dropped(self):
        meta = server.clean_meta({"client_id": "abcdefgh", "lat": 999, "lon": "26", "heading": float("nan"),
                                  "heading_trust": "good", "time": "yesterday", "note": "a\x00b" + "x" * 2000})
        self.assertEqual((meta["lat"], meta["lon"], meta["heading"], meta["heading_trust"], meta["time"]),
                         (None, None, None, "none", None))
        self.assertEqual(len(meta["note"]), 1000)
        self.assertNotIn("\x00", meta["note"])

    def test_csrf(self):
        good = self.post_headers()
        for change in ({"X-CSRF-Token": "0" * 64}, {"X-CSRF-Token": None}, {"Origin": "https://evil.example"},
                       {"Origin": None}, {"Sec-Fetch-Site": "cross-site"}):
            headers = {k: v for k, v in {**good, **change}.items() if v is not None}
            self.assertEqual(self.request("POST", "/api/photos", jpeg(), headers)[0], 403, change)
        # A token issued to another identity does not work.
        self.assertEqual(self.request("POST", "/api/photos", jpeg(), good, auth=token(sub="other"))[0], 403)
        self.assertEqual(self.request("DELETE", "/api/photos/20260101T000000Z-00000000")[0], 403)

    def test_no_path_traversal(self):
        (self.data / "secret.jpg").write_bytes(b"secret")
        for path in ("/../server.py", "/photos/../secret.jpg", "/photos/%2e%2e%2fsecret.jpg", "/static/app.js",
                     "/server.py", "//etc/passwd"):
            self.assertEqual(self.request("GET", path)[0], 404, path)

    def test_security_headers(self):
        headers = self.request("GET", "/")[2]
        self.assertIn("default-src 'none'", headers["Content-Security-Policy"])
        self.assertNotIn("Python", headers["Server"])


if __name__ == "__main__":
    unittest.main()
