import tempfile
import unittest
from contextlib import closing, redirect_stdout
from io import StringIO
from pathlib import Path
from unittest.mock import patch

from tools import regression as reg


class RegressionTests(unittest.TestCase):
    def setUp(self):
        folder = self.enterContext(tempfile.TemporaryDirectory())
        self.enterContext(patch.object(reg, "DB", Path(folder) / "history.sqlite3"))
        self.enterContext(patch.object(reg, "LOCK", Path(folder) / "lock.sqlite3"))
        self.enterContext(redirect_stdout(StringIO()))

    def test_no_false_pass(self):
        for kind, code, log in (("py",0,"Ran 0 tests in 0s"), ("js",0,""), ("check",1,"")):
            self.assertEqual(reg.result(kind,code,log)[0], "失败")
        self.assertEqual(reg.result("py",0,"Ran 3 tests in 1s\nOK (skipped=1)"),
                         ("待验证",2,0,1))
        self.assertEqual(reg.result("js",1,"# tests 2\n# pass 1\n# fail 1"),
                         ("失败",1,1,0))
        self.assertEqual(reg.result("browser",3,"")[0], "待验证")

    def test_shared_unavailable_does_not_run_live_browser(self):
        jobs = [("HTTP","shared",[]),("浏览器","live",[])]
        with patch.object(reg,"plan",return_value=jobs), patch.object(reg,"execute",
                return_value=("待验证",0,0,0,"offline")) as execute:
            self.assertEqual(reg.run("手动",8766),2)
            execute.assert_called_once()
        with closing(reg.connect()) as db:
            self.assertEqual(db.execute("SELECT count(*) FROM steps WHERE status='待验证'").fetchone()[0],2)

    def test_failure_and_rerun_history(self):
        with patch.object(reg,"plan",return_value=[("检查","check",[])]), patch.object(reg,"execute",
                side_effect=[("失败",0,1,0,"bad"),("通过",1,0,0,"ok")]):
            self.assertEqual(reg.run("手动",8766),1)
            self.assertEqual(reg.run("手动",8766),0)
        with closing(reg.connect()) as db:
            self.assertEqual([r[0] for r in db.execute("SELECT status FROM runs ORDER BY id")],["失败","通过"])

    def test_lock_and_interruption(self):
        with reg.exclusive(), self.assertRaises(RuntimeError):
            with reg.exclusive():
                pass
        with patch.object(reg,"plan",return_value=[("检查","check",[])]), patch.object(
                reg,"execute",side_effect=KeyboardInterrupt), self.assertRaises(KeyboardInterrupt):
            reg.run("手动",8766)
        with closing(reg.connect()) as db:
            self.assertEqual(db.execute("SELECT status FROM runs").fetchone()[0],"中断")
            self.assertEqual(db.execute("SELECT status FROM steps").fetchone()[0],"待验证")

    def test_suite_includes_all_clients(self):
        names = [job[0] for job in reg.plan(8766)]
        for name in ("商家端","用户端接口","运营端","后台详情与管理","隔离浏览器 · 四端","共享浏览器 · 四端"):
            self.assertIn(name,names)
