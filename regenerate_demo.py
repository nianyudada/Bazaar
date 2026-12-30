"""Regenerate local business examples while preserving the supplied community rows.

Run with --apply after stopping the local server. A SQLite backup is made first.
"""
import argparse
import json
import re
import random
import sqlite3
from datetime import datetime, timedelta
from pathlib import Path
import app
from demo_merchants import PROFILES, encode_products


def run():
    rng = random.Random(271227)
    backup = app.ROOT / ("local-demo-before-regeneration-" + datetime.now().strftime("%Y%m%d-%H%M%S-%f") + ".sqlite3")
    with sqlite3.connect(app.DB) as src, sqlite3.connect(backup) as dst:
        src.backup(dst)
    app.init()
    app.import_community_seed()
    app.migrate_workflow()
    import apply_region_evidence
    apply_region_evidence.apply()
    with app.connect() as c:
        c.execute("BEGIN IMMEDIATE")
        # Regional records are maintained from sourced evidence only.
        # Only local business examples are replaced. Source rows and regional records remain.
        for table in ("ledger","bookings","events","contracts","merchants","logs"):
            c.execute("DELETE FROM "+table)
        now=datetime.now().replace(second=0,microsecond=0)
        iso=lambda d:d.isoformat(timespec="minutes")
        for i,(name,cat,products) in enumerate(PROFILES,1):
            c.execute("INSERT INTO merchants(id,name,category,contact,status,products) VALUES(?,?,?,?,?,?)",
                (i,name,cat,f"模拟联系人{i:02d}","正常",encode_products(products)))
            c.execute("INSERT INTO contracts(id,merchant_id,start,end,total) VALUES(?,?,?,?,?)",
                (i,i,(now-timedelta(days=180)).date().isoformat(),(now+timedelta(days=185)).date().isoformat(),200))
        venues=list(c.execute("""SELECT v.* FROM venues v JOIN region_verifications r
            ON r.entity='venue' AND r.entity_id=v.id AND r.field='name'
            WHERE v.area_id IS NOT NULL ORDER BY v.id"""))
        # Spread examples across districts and streets before repeating an estate.
        groups={}
        for v in venues: groups.setdefault(v["district"],[]).append(v)
        for group in groups.values(): rng.shuffle(group)
        selected=[]
        while any(groups.values()):
            for district in sorted(groups):
                if groups[district]: selected.append(groups[district].pop())
        if not selected: raise ValueError("缺少活动小区")
        schedule=(["报名"]*10+["确认"]*6+["进行"]*4+["结束"]*12+["待开"]*3+["草稿"]*2+["取消"]*2)
        for i, state in enumerate(schedule,1):
            v=selected[(i-1)%len(selected)]
            if state=="报名": offsets=(-2,2,4,4.25)
            elif state=="确认": offsets=(-5,-2,2,2.25)
            elif state=="进行": offsets=(-6,-3,-0.1,0.15)
            elif state=="结束": offsets=(-12,-9,-7,-6.75)
            else: offsets=(1,4,6,6.25)
            # Separate dates for repeated examples and use local timestamps.
            shift=(i%3) if state=="结束" else 0
            ts=[now+timedelta(days=n-shift) for n in offsets]
            title=v["name"]+" "+ts[2].date().isoformat()
            status="草稿" if state=="草稿" else "已取消" if state=="取消" else "已发布"
            cap=rng.choice([6,8,10,12,15])
            c.execute("""INSERT INTO events(id,title,area_id,date,location,requirement,capacity,deadline,status,
                venue_id,signup_start,signup_end,event_start,event_end) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                (i,title,v["area_id"],ts[2].date().isoformat(),v["name"]+"公共活动空间",
                 "模拟便民服务活动，商家需按时到场",cap,ts[1].date().isoformat(),status,
                 v["id"],*(iso(t) for t in ts)))
            if state in ("待开","草稿","取消"): continue
            count=rng.randint(2,cap)
            for mid in rng.sample(range(1,len(PROFILES)+1),min(count,len(PROFILES))):
                bstatus=("待审核" if state=="报名" else
                         rng.choice(["已确认","已确认","待审核","已拒绝"]) if state=="确认" else
                         rng.choice(["已确认","已核销","缺席"]) if state=="结束" else "已确认")
                bid=c.execute("""INSERT INTO bookings(event_id,merchant_id,contract_id,status,source,created)
                    VALUES(?,?,?,?,?,?)""",(i,mid,mid,bstatus,rng.choice(["商家报名","商家报名","运营代报名"]),iso(ts[0]+timedelta(minutes=rng.randint(1,90))))).lastrowid
                if bstatus=="已确认":
                    con=c.execute("SELECT * FROM contracts WHERE id=?",(mid,)).fetchone()
                    before=con["total"]+con["adjustment"]-con["held"]-con["used"]
                    c.execute("UPDATE contracts SET held=held+1 WHERE id=?",(mid,))
                    c.execute("""INSERT INTO ledger(contract_id,booking_id,kind,delta,before_value,after_value,reason,operator,time)
                        VALUES(?,?,'预占',-1,?,?,'模拟运营审核','运营演示员',?)""",(mid,bid,before,before-1,iso(ts[1])))
                elif bstatus=="已核销":
                    con=c.execute("SELECT * FROM contracts WHERE id=?",(mid,)).fetchone()
                    before=con["total"]+con["adjustment"]-con["held"]-con["used"]
                    c.execute("UPDATE contracts SET used=used+1 WHERE id=?",(mid,))
                    c.execute("""INSERT INTO ledger(contract_id,booking_id,kind,delta,before_value,after_value,reason,operator,time)
                        VALUES(?,?,'预占',-1,?,?,'模拟运营审核','运营演示员',?)""",(mid,bid,before,before-1,iso(ts[1])))
                    c.execute("""INSERT INTO ledger(contract_id,booking_id,kind,delta,before_value,after_value,reason,operator,time)
                        VALUES(?,?,'核销',0,?,?,'模拟现场核销','运营演示员',?)""",(mid,bid,before-1,before-1,iso(ts[2])))
        c.execute("INSERT INTO logs(action,target,operator,time) VALUES('重新生成模拟数据','本地活动与商家','系统',?)",(iso(now),))
    s=app.snapshot()
    print(f"备份：{backup.name}")
    print(f"活动 {len(s['events'])}，商家 {len(s['merchants'])}，报名 {len(s['bookings'])}，权益流水 {len(s['ledger'])}")
    print("原始社区清单行",len(s["community_rows"]))


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--apply",action="store_true",help="备份并替换本地模拟业务数据")
    args=parser.parse_args()
    if args.apply: run()
    else: print("停止本地服务后使用 python regenerate_demo.py --apply")
