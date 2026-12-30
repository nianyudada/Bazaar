"""Reduce the original local sample merchants, retaining a full SQLite backup."""
import argparse
import sqlite3
from contextlib import closing
from datetime import datetime

import app
from demo_merchants import PROFILES, encode_products


def original_profile(i):
    brands = ["青禾","邻里","拾光","麦田","悦享","和美","小满","橙心","四季","乐邻"]
    categories = ["餐饮美食","花艺绿植","文化阅读","生活服务","健康服务","手工体验"]
    suffixes = ["便民店","生活馆","服务站","体验铺"]
    return (brands[(i-1)%10]+suffixes[(i-1)//10], categories[(i-1)%6], f"模拟联系人{i:02d}", "正常")


def run():
    with app.connect() as c:
        legacy = [r["id"] for r in c.execute("SELECT * FROM merchants")
                  if 1 <= r["id"] <= 36 and
                  tuple(r[k] for k in ("name","category","contact","status")) == original_profile(r["id"])
                  and ("products" not in r.keys() or r["products"] in ("", "[]", None))]
    if not legacy:
        print("没有待调整的原始模拟商家")
        return
    backup = app.ROOT / ("local-demo-before-merchant-reduction-"+datetime.now().strftime("%Y%m%d-%H%M%S-%f")+".sqlite3")
    with closing(sqlite3.connect(app.DB)) as src, closing(sqlite3.connect(backup)) as dst:
        src.backup(dst)
    app.init()
    removed = [i for i in legacy if i > len(PROFILES)]
    with app.connect() as c:
        c.execute("BEGIN IMMEDIATE")
        # Recheck the original profile before changing any record.
        for i in legacy:
            r=c.execute("SELECT * FROM merchants WHERE id=?",(i,)).fetchone()
            if not r or tuple(r[k] for k in ("name","category","contact","status")) != original_profile(i):
                raise ValueError("商家资料已变化，已取消本次调整")
        for i in removed:
            c.execute("DELETE FROM ledger WHERE contract_id IN (SELECT id FROM contracts WHERE merchant_id=?) OR booking_id IN (SELECT id FROM bookings WHERE merchant_id=?)",(i,i))
            c.execute("DELETE FROM bookings WHERE merchant_id=?",(i,))
            c.execute("DELETE FROM contracts WHERE merchant_id=?",(i,))
            c.execute("DELETE FROM merchants WHERE id=?",(i,))
        for i in legacy:
            if i <= len(PROFILES):
                name,category,products=PROFILES[i-1]
                c.execute("UPDATE merchants SET name=?,category=?,products=? WHERE id=?",
                          (name,category,encode_products(products),i))
        c.execute("INSERT INTO logs(action,target,operator,time) VALUES(?,?,?,?)",
                  ("调整模拟商家","本地模拟商家","系统",app.stamp()))
    print(f"备份：{backup.name}，移除原始模拟商家 {len(removed)} 家")


if __name__ == "__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--apply",action="store_true")
    if parser.parse_args().apply:
        run()
    else:
        print("使用 python reduce_demo_merchants.py --apply 备份并调整本地模拟商家")
