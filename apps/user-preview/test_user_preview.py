"""Local resident preview integration tests using an isolated SQLite database."""
import json
import sys
import tempfile
import threading
import unittest
from datetime import datetime, timedelta
from http.server import ThreadingHTTPServer
from pathlib import Path
from urllib.request import Request, urlopen

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
import app


class QuietHandler(app.Handler):
    def log_message(self, *args):
        pass


class UserPreviewTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.original_db = app.DB
        app.DB = Path(self.temp.name) / "resident.sqlite3"
        app.init()
        app.migrate_workflow()
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), QuietHandler)
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.base = f"http://127.0.0.1:{self.server.server_port}"

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join()
        app.DB = self.original_db
        self.temp.cleanup()

    def get(self, path):
        with urlopen(self.base + path) as response:
            return response.read()

    def action(self, **payload):
        request = Request(self.base + "/api/action", json.dumps(payload).encode(),
                          {"Content-Type": "application/json"}, method="POST")
        with urlopen(request) as response:
            return json.load(response)

    def state(self):
        return json.loads(self.get("/api/state"))

    def test_publish_cancel_and_shared_data(self):
        for path in ("/user-preview", "/user-preview/", "/user-preview/user.css", "/user-preview/user.js",
                     "/", "/merchant", "/operator-preview", "/operator-preview/"):
            self.assertTrue(self.get(path))
        now = datetime.now()
        ts = lambda n: (now + timedelta(days=n)).isoformat(timespec="minutes")
        self.action(action="event_create", venue_id=1, title="居民预览联动活动",
                    capacity=3, signup_start=ts(-1), signup_end=ts(1),
                    event_start=ts(2), event_end=ts(3), status="草稿")
        event_id = max(e["id"] for e in self.state()["events"])
        event = lambda: next(e for e in self.state()["events"] if e["id"] == event_id)
        self.assertEqual(event()["status"], "草稿")
        self.action(action="publish", id=event_id)
        published = event()
        self.assertEqual(published["title"], "居民预览联动活动")
        self.assertEqual(published["status"], "已发布")
        self.assertTrue(published["community"] and published["event_start"] and published["location"])
        self.action(action="event_cancel", id=event_id)
        self.assertEqual(event()["status"], "已取消")

    def test_empty_state(self):
        with app.connect() as connection:
            connection.execute("DELETE FROM ledger")
            connection.execute("DELETE FROM bookings")
            connection.execute("DELETE FROM events")
        self.assertEqual(self.state()["events"], [])
        self.assertIn("暂无相关活动".encode(), self.get("/user-preview/user.js"))


if __name__ == "__main__":
    unittest.main()
