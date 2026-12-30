import tempfile
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
import unittest
from datetime import datetime, timedelta
from pathlib import Path
import app

class FlowTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(setattr, app, "DB", app.DB)
        app.DB = Path(self.tmp.name) / "test.sqlite3"
        app.init()
        app.migrate_workflow()

    def tearDown(self):
        self.tmp.cleanup()

    def set_phase(self, phase):
        now=datetime.now()
        offsets={"报名":[-2,2,3,4],"确认":[-3,-2,2,3],"结束":[-4,-3,-2,-1]}[phase]
        times=[(now+timedelta(days=n)).isoformat(timespec="minutes") for n in offsets]
        with app.connect() as c:
            c.execute("UPDATE events SET signup_start=?,signup_end=?,event_start=?,event_end=? WHERE id=1",times)

    def test_manual_settlement_and_reversal(self):
        def contract():
            return next(c for c in app.snapshot()["contracts"] if c["id"] == 5)
        baseline = contract()
        initial = baseline["available"]
        def check_counts(held, used):
            current = contract()
            self.assertEqual(current["held"], baseline["held"] + held)
            self.assertEqual(current["used"], baseline["used"] + used)
        self.set_phase("确认")
        app.action({"action":"approve","id":5})
        self.assertEqual(contract()["available"], initial-1)
        self.set_phase("结束")
        booking=lambda: next(b for b in app.snapshot()["bookings"] if b["id"]==5)
        self.assertEqual(booking()["status"], "已确认")
        self.assertEqual(booking()["display_status"], "待运营处理")
        check_counts(1, 0)
        self.assertEqual(contract()["available"], initial-1)
        with self.assertRaises(ValueError):
            app.action({"action":"redeem","id":5})
        app.action({"action":"redeem","id":5,"reason":"核对现场签到"})
        self.assertEqual(booking()["status"], "已核销")
        check_counts(0, 1)
        with self.assertRaises(ValueError):
            app.action({"action":"redeem","id":5,"reason":"重复"})
        self.assertEqual(contract()["available"], initial-1)
        app.action({"action":"undo","id":5,"reason":"演示撤销"})
        check_counts(1, 0)
        self.assertEqual(booking()["status"], "已确认")
        self.assertEqual(contract()["available"], initial-1)
        app.action({"action":"absent","id":5,"reason":"现场确认未到"})
        self.assertEqual(contract()["available"], initial)
        self.assertEqual(booking()["status"], "缺席")
        check_counts(0, 0)

    def test_review_during_signup_and_no_automatic_settlement(self):
        self.set_phase("报名")
        app.action({"action":"approve","id":5})
        self.set_phase("结束")
        for _ in range(2):
            b=next(b for b in app.snapshot()["bookings"] if b["id"]==5)
            self.assertEqual(b["status"],"已确认")
        app.action({"action":"reject","id":6,"reason":"活动已结束"})

    def test_duplicate_booking(self):
        self.set_phase("报名")
        with self.assertRaises(ValueError):
            app.action({"action":"book","event_id":1,"merchant_id":1})

    def test_concurrent_approval_and_cancel(self):
        self.set_phase("确认")
        def held():
            return next(c["held"] for c in app.snapshot()["contracts"] if c["id"] == 5)
        before = held()
        barrier = Barrier(2)
        def approve(_):
            barrier.wait(timeout=5)
            try:
                app.action({"action":"approve","id":5})
                return True
            except ValueError:
                return False
        with ThreadPoolExecutor(max_workers=2) as pool:
            self.assertCountEqual(pool.map(approve, range(2)), [True,False])
        self.assertEqual(held(), before + 1)
        app.action({"action":"cancel","id":5,"reason":"取消测试"})
        self.assertEqual(held(), before)
        with app.connect() as c:
            kinds = [r[0] for r in c.execute(
                "SELECT kind FROM ledger WHERE booking_id=5 ORDER BY id DESC LIMIT 2")]
        self.assertEqual(kinds, ["释放","预占"])

    def test_invalid_contract_and_exhausted_rights_block_approval(self):
        self.set_phase("确认")
        with app.connect() as c:
            original = c.execute("SELECT end FROM contracts WHERE id=5").fetchone()[0]
            c.execute("UPDATE contracts SET end='2000-01-01' WHERE id=5")
        with self.assertRaisesRegex(ValueError,"合同"):
            app.action({"action":"approve","id":5})
        with app.connect() as c:
            c.execute("UPDATE contracts SET end=?,total=used+held-adjustment WHERE id=5",(original,))
        with self.assertRaisesRegex(ValueError,"权益"):
            app.action({"action":"approve","id":5})
        self.assertEqual(next(b["status"] for b in app.snapshot()["bookings"] if b["id"]==5),"待审核")

    def test_create_default_name_and_capacity(self):
        now=datetime.now()
        ts=lambda n:(now+timedelta(days=n)).isoformat(timespec="minutes")
        app.action({"action":"event_create","venue_id":1,"title":"","capacity":1,
                    "signup_start":ts(-1),"signup_end":ts(1),"event_start":ts(2),
                    "event_end":ts(3),"status":"已发布"})
        s=app.snapshot()
        e=max(s["events"],key=lambda x:x["id"])
        self.assertEqual(e["title"],next(v["name"] for v in s["venues"] if v["id"]==1)+" "+ts(2)[:10])
        self.assertEqual(e["phase"],"商家报名阶段")
        app.action({"action":"book","event_id":e["id"],"merchant_id":1})
        with self.assertRaises(ValueError):
            app.action({"action":"book","event_id":e["id"],"merchant_id":2})

if __name__ == "__main__":
    unittest.main()
