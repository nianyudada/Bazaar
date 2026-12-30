import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path

import app
import reduce_demo_merchants
from demo_merchants import product_tags


class ManagementTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.old_db,self.old_root=app.DB,app.ROOT
        app.ROOT=Path(self.tmp.name)
        app.DB=app.ROOT/"test.sqlite3"
        app.init()
        app.migrate_workflow()

    def tearDown(self):
        app.DB,app.ROOT=self.old_db,self.old_root
        self.tmp.cleanup()

    def test_register_replaces_demo_and_survives_restart(self):
        import json
        app.import_community_seed()
        state = app.snapshot()
        self.assertEqual(len(state["community_columns"]),18)
        self.assertEqual(len(state["community_rows"]),3)
        self.assertEqual(len(state["venues"]),3)
        self.assertEqual(len(state["areas"]),1)
        self.assertEqual(len(state["events"]),8)
        rows=state["community_rows"]
        self.assertEqual(rows[0]["area_id"],rows[1]["area_id"])
        self.assertEqual(sum(r["area_id"] is None for r in rows),0)
        self.assertEqual(sum(r["formula"] for r in rows),3)
        vals=dict.fromkeys(state["community_columns"],"")
        vals.update(json.loads(rows[0]["values_json"]))
        vals["社区总户数"]="20"
        vals["倍数"]="2.5"
        vals["备注"]="测试"
        app.action({"action":"community_row","number":3,"values":vals})
        app.import_community_seed()
        saved=json.loads(app.snapshot()["community_rows"][0]["values_json"])
        self.assertEqual(saved["社区总人数"],"50")
        self.assertEqual(saved["备注"],"测试")
        with app.connect() as db:
            self.assertFalse(db.execute("PRAGMA foreign_key_check").fetchall())

    def test_products_and_user_status(self):
        self.assertEqual(product_tags("橘子，鸡蛋、橘子"),["橘子","鸡蛋"])
        app.action({"action":"merchant","id":1,"name":"青禾果蔬有限公司",
                    "category":"果蔬生鲜","products":"橘子，鸡蛋","status":"正常"})
        app.action({"action":"user_status","id":1,"status":"停用"})
        app.action({"action":"staff","id":1,"name":"运营演示员","role":"现场核销员"})
        s=app.snapshot()
        self.assertEqual(s["merchants"][0]["products"],["橘子","鸡蛋"])
        self.assertEqual(s["users"][0]["status"],"停用")
        self.assertEqual(len(s["staff"]),2)

    def test_reduction_preserves_references_and_is_repeatable(self):
        with app.connect() as c:
            for i in range(1,37):
                name,category,contact,status=reduce_demo_merchants.original_profile(i)
                if i<=10:
                    c.execute("UPDATE merchants SET name=?,category=?,contact=?,status=?,products='[]' WHERE id=?",
                              (name,category,contact,status,i))
                else:
                    c.execute("INSERT INTO merchants(id,name,category,contact,status) VALUES(?,?,?,?,?)",
                              (i,name,category,contact,status))
                    c.execute("INSERT INTO contracts(id,merchant_id,start,end,total) VALUES(?,?,?,?,?)",
                              (i,i,"2020-01-01","2099-01-01",200))
        reduce_demo_merchants.run()
        reduce_demo_merchants.run()
        self.assertEqual(len(app.snapshot()["merchants"]),10)
        self.assertTrue(list(app.ROOT.glob("local-demo-before-merchant-reduction-*.sqlite3")))
        with closing(sqlite3.connect(app.DB)) as c:
            self.assertEqual(c.execute("PRAGMA foreign_key_check").fetchall(),[])


if __name__=="__main__":
    unittest.main()
