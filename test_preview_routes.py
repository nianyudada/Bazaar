"""Check retained preview routes against the shared local service."""
import tempfile
import threading
import unittest
from unittest.mock import patch
import json
import io
from contextlib import redirect_stdout
import check_local_demo
from http.server import ThreadingHTTPServer
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import urlopen

import app


class QuietHandler(app.Handler):
    def log_message(self, *args):
        pass


class PreviewRoutesTests(unittest.TestCase):
    def test_admin_and_independent_merchant_share_service(self):
        with tempfile.TemporaryDirectory() as directory:
            original_db = app.DB
            try:
                app.DB = Path(directory) / "preview.sqlite3"
                app.init()
                app.migrate_workflow()
                with ThreadingHTTPServer(("127.0.0.1", 0), QuietHandler) as server:
                    thread = threading.Thread(target=server.serve_forever, daemon=True)
                    thread.start()
                    try:
                        with redirect_stdout(io.StringIO()):
                            check_local_demo.check(f"http://127.0.0.1:{server.server_port}")
                        def get(path):
                            with urlopen(f"http://127.0.0.1:{server.server_port}{path}") as response:
                                return response.read()

                        self.assertEqual(get("/"), get("/?preview=legacy"))
                        admin_script = get("/app.js")
                        self.assertNotIn(b"legacy-merchant-preview", admin_script)
                        self.assertNotIn(b"openLegacyPreview", admin_script)
                        self.assertIn(b"/api/previews", admin_script)
                        status=json.loads(get("/api/previews"))
                        self.assertTrue(status["backendCurrent"])
                        self.assertEqual({p["path"] for p in status["links"]},
                                         {"/merchant","/user-preview","/operator-preview"})
                        for preview in status["links"]:
                            self.assertTrue(preview["ready"])
                            for path in [preview["path"],*preview["assets"]]:
                                self.assertTrue(get(path))
                        self.assertTrue(get("/user-preview"))
                        self.assertTrue(get("/operator-preview"))
                        with self.assertRaises(HTTPError) as missing:
                            get("/legacy-merchant-preview.js")
                        self.assertEqual(missing.exception.code, 404)
                        self.assertTrue(get("/merchant"))
                        self.assertTrue(get("/merchant/merchant.js"))
                        self.assertIn(b'"events"', get("/api/state"))
                    finally:
                        server.shutdown()
                        thread.join()
            finally:
                app.DB = original_db

    def test_preview_status_reports_stale_backend_and_missing_assets(self):
        with patch.object(app, "source_version", return_value="changed"):
            self.assertFalse(app.preview_status()["backendCurrent"])
        with patch.dict(app.PREVIEW_FILES, {"/merchant/merchant.js":("missing-demo.js","text/javascript")}):
            merchant=next(p for p in app.preview_status()["links"] if p["path"]=="/merchant")
            self.assertFalse(merchant["ready"])
            self.assertIn("/merchant/merchant.js",merchant["missing"])
