"""Local integration checks for the merchant simulator and shared demo service."""
import json
import sys
import tempfile
import threading
import unittest
from datetime import datetime, timedelta
from http.server import ThreadingHTTPServer
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request, urlopen

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
import app


class QuietHandler(app.Handler):
    def log_message(self, *args):
        pass


class MerchantFlowTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.old_db = app.DB
        app.DB = Path(self.temp.name) / "merchant-test.sqlite3"
        app.init()
        app.migrate_workflow()
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), QuietHandler)
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.base = "http://127.0.0.1:" + str(self.server.server_port)

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join()
        app.DB = self.old_db
        self.temp.cleanup()

    def get(self, path):
        with urlopen(self.base + path) as response:
            return response.read()

    def state(self):
        return json.loads(self.get("/api/state"))

    def action(self, **payload):
        request = Request(self.base + "/api/action", json.dumps(payload).encode(),
                          {"Content-Type": "application/json"}, method="POST")
        with urlopen(request) as response:
            return json.load(response)

    def test_shared_publishing_booking_approval_and_settlement(self):
        for path in ("/merchant", "/merchant/merchant.js", "/merchant/merchant.css", "/"):
            self.assertTrue(self.get(path))
        now = datetime.now()
        ts = lambda days: (now + timedelta(days=days)).isoformat(timespec="minutes")
        self.action(action="event_create", venue_id=1, title="商家联动测试", capacity=3,
                    signup_start=ts(-1), signup_end=ts(1), event_start=ts(2),
                    event_end=ts(3), status="草稿")
        event_id = max(e["id"] for e in self.state()["events"])
        self.action(action="publish", id=event_id)
        self.assertEqual(next(e for e in self.state()["events"] if e["id"] == event_id)["phase"], "商家报名阶段")
        available = lambda s: next(c["available"] for c in s["contracts"] if c["merchant_id"] == 1)
        initial = available(self.state())
        self.action(action="book", event_id=event_id, merchant_id=1, source="商家报名")
        booking = next(b for b in self.state()["bookings"] if b["event_id"] == event_id)
        self.assertEqual(booking["status"], "待审核")
        # Advance the test fixture into the review phase without waiting days.
        with app.connect() as c:
            c.execute("UPDATE events SET signup_start=?,signup_end=? WHERE id=?",
                      (ts(-3), ts(-2), event_id))
        self.action(action="approve", id=booking["id"])
        approved = self.state()
        self.assertEqual(available(approved), initial - 1)
        self.assertEqual(next(b["status"] for b in approved["bookings"] if b["id"] == booking["id"]), "已确认")
        with app.connect() as c:
            c.execute("UPDATE events SET event_start=?,event_end=? WHERE id=?",
                      (ts(-1), ts(1), event_id))
        self.action(action="redeem", id=booking["id"])
        with self.assertRaises(HTTPError):
            self.action(action="redeem", id=booking["id"])
        settled = self.state()
        self.assertEqual(available(settled), initial - 1)
        self.assertEqual(next(b["status"] for b in settled["bookings"] if b["id"] == booking["id"]), "已核销")
        entries = [l for l in settled["ledger"] if l["booking_id"] == booking["id"]]
        self.assertEqual([l["kind"] for l in entries], ["核销", "预占"])
        with app.connect() as c:
            c.execute("UPDATE events SET event_end=? WHERE id=?", (ts(-0.5), event_id))
        self.assertEqual(len([l for l in self.state()["ledger"] if l["booking_id"] == booking["id"]]), 2)


if __name__ == "__main__":
    unittest.main()
