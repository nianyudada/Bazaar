import json
import tempfile
import threading
import unittest
from http.server import ThreadingHTTPServer
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import urlopen

import app


class QuietHandler(app.Handler):
    def log_message(self, *args):
        pass


class BusinessIdentityTests(unittest.TestCase):
    def test_shared_display_and_switch(self):
        with tempfile.TemporaryDirectory() as tmp:
            previous = app.DB
            try:
                app.DB = Path(tmp) / "identity.sqlite3"
                app.init()
                app.migrate_workflow()
                with ThreadingHTTPServer(("127.0.0.1", 0), QuietHandler) as server:
                    thread = threading.Thread(target=server.serve_forever, daemon=True)
                    thread.start()
                    base = f"http://127.0.0.1:{server.server_port}"

                    def get(path):
                        with urlopen(base + path) as response:
                            return response.read()

                    try:
                        phones = json.loads(get("/api/identities"))["phones"]
                        default = json.loads(get("/api/identity"))
                        self.assertEqual(default["currentRole"], "user")
                        self.assertEqual(default["phone"], phones[0])
                        self.assertEqual([r["key"] for r in default["roles"]],
                                         ["user", "merchant", "operator"])
                        for role in ("merchant", "operator", "user"):
                            result = json.loads(get(f"/api/identity?phone={phones[0]}&role={role}"))
                            self.assertEqual(result["currentRole"], role)
                            self.assertTrue(next(r for r in result["roles"] if r["key"] == role)["businessId"])
                        with self.assertRaises(HTTPError) as error:
                            get(f"/api/identity?phone={phones[-1]}&role=operator")
                        self.assertEqual(error.exception.code, 400)
                        for path in ("/", "/merchant", "/user-preview", "/operator-preview"):
                            self.assertIn(b"/identity-preview.js", get(path))
                        self.assertIn(b"LinjuIdentityReady", get("/identity-preview.js"))
                        self.assertIn(b"LinjuIdentityReady", get("/merchant/merchant.js"))
                    finally:
                        server.shutdown()
                        thread.join()
            finally:
                app.DB = previous
