"""Operator preview and shared demo workflow integration."""
import json
import tempfile
import threading
import unittest
from datetime import datetime, timedelta
from http.server import ThreadingHTTPServer
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request, urlopen

import app


class QuietHandler(app.Handler):
    def log_message(self, *args):
        pass


class OperatorPreviewTests(unittest.TestCase):
    def test_shared_manual_settlement(self):
        with tempfile.TemporaryDirectory() as tmp:
            old_db = app.DB
            try:
                app.DB = Path(tmp) / "operator.sqlite3"
                app.init()
                app.migrate_workflow()
                with ThreadingHTTPServer(("127.0.0.1", 0), QuietHandler) as server:
                    thread = threading.Thread(target=server.serve_forever, daemon=True)
                    thread.start()
                    base = f"http://127.0.0.1:{server.server_port}"

                    def get(path):
                        with urlopen(base + path) as response:
                            return response.read()

                    def state():
                        return json.loads(get("/api/state"))

                    def act(**payload):
                        req = Request(base + "/api/action", json.dumps(payload).encode(),
                                      {"Content-Type": "application/json"})
                        with urlopen(req) as response:
                            return json.load(response)

                    try:
                        self.assertIn("运营工作台".encode(), get("/operator-preview"))
                        self.assertTrue(get("/merchant"))
                        self.assertTrue(get("/user-preview"))
                        now = datetime.now()
                        ts = lambda n: (now + timedelta(days=n)).isoformat(timespec="minutes")
                        act(action="event_create", venue_id=1, title="移动端联动测试",
                            capacity=3, signup_start=ts(-1), signup_end=ts(1),
                            event_start=ts(2), event_end=ts(3), status="已发布")
                        eid = max(e["id"] for e in state()["events"])
                        available = lambda: next(c["available"] for c in state()["contracts"] if c["merchant_id"] == 1)
                        initial = available()
                        act(action="book", event_id=eid, merchant_id=1, source="商家报名")
                        bid = next(b["id"] for b in state()["bookings"] if b["event_id"] == eid)
                        act(action="approve", id=bid)
                        self.assertEqual(available(), initial - 1)
                        with app.connect() as c:
                            c.execute("UPDATE events SET signup_start=?,signup_end=?,event_start=?,event_end=? WHERE id=?",
                                      (ts(-4), ts(-3), ts(-2), ts(-1), eid))
                        booking = lambda: next(b for b in state()["bookings"] if b["id"] == bid)
                        self.assertEqual(booking()["display_status"], "待运营处理")
                        with self.assertRaises(HTTPError):
                            act(action="redeem", id=bid)
                        act(action="redeem", id=bid, reason="核对现场签到")
                        self.assertEqual(booking()["status"], "已核销")
                        with self.assertRaises(HTTPError):
                            act(action="redeem", id=bid, reason="重复")
                        self.assertEqual(available(), initial - 1)
                        act(action="undo", id=bid, reason="误操作")
                        self.assertEqual(booking()["display_status"], "待运营处理")
                        act(action="absent", id=bid, reason="现场确认未到")
                        self.assertEqual(booking()["status"], "缺席")
                        self.assertEqual(available(), initial)
                        entries = [l for l in state()["ledger"] if l["booking_id"] == bid]
                        self.assertIn("核对现场签到", [l["reason"] for l in entries])
                    finally:
                        server.shutdown()
                        thread.join()
            finally:
                app.DB = old_db
