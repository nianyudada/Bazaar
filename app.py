import csv
import community_register
import hashlib
import io
import json
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timedelta
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse, parse_qs
from demo_merchants import PROFILES, encode_products
from demo_identity import identities, identity_result, initialize_bindings

ROOT = Path(__file__).resolve().parent
DB = ROOT / "local-demo.sqlite3"

# Shared by the HTTP router and the admin shortcut list.
PREVIEW_LINKS = [
    {"label":"商家模拟端", "path":"/merchant", "assets":["/merchant/merchant.js","/merchant/merchant.css"]},
    {"label":"用户端模拟", "path":"/user-preview", "assets":["/user-preview/user.js","/user-preview/user.css"]},
    {"label":"运营移动端模拟", "path":"/operator-preview", "assets":[]},
]
PREVIEW_FILES = {
    "/merchant":("apps/miniapp/index.html","text/html"),
    "/merchant/":("apps/miniapp/index.html","text/html"),
    "/merchant/merchant.js":("apps/miniapp/merchant.js","text/javascript"),
    "/merchant/merchant.css":("apps/miniapp/merchant.css","text/css"),
    "/user-preview":("apps/user-preview/index.html","text/html"),
    "/user-preview/":("apps/user-preview/index.html","text/html"),
    "/user-preview/user.js":("apps/user-preview/user.js","text/javascript"),
    "/user-preview/user.css":("apps/user-preview/user.css","text/css"),
    "/operator-preview":("apps/operator-preview/index.html","text/html"),
    "/operator-preview/":("apps/operator-preview/index.html","text/html"),
    "/identity-preview.js":("identity-preview.js","text/javascript"),
}

def source_version():
    return hashlib.sha256((ROOT/"app.py").read_bytes()).hexdigest()[:12]

RUNNING_VERSION = source_version()

def preview_status():
    links=[]
    for link in PREVIEW_LINKS:
        paths=[link["path"],*link["assets"]]
        missing=[p for p in paths if p not in PREVIEW_FILES or not (ROOT/PREVIEW_FILES[p][0]).is_file()]
        links.append({**link,"ready":not missing,"missing":missing})
    return {"runningVersion":RUNNING_VERSION,"diskVersion":source_version(),
            "backendCurrent":RUNNING_VERSION==source_version(),"links":links}

def stamp():
    return datetime.now().isoformat(timespec="minutes")

def day(offset=0):
    return (datetime.now() + timedelta(days=offset)).strftime("%Y-%m-%d")

def phase(e, now=None):
    if e["status"] in ("草稿","已取消"): return e["status"]
    now=now or datetime.now()
    times=[datetime.fromisoformat(e[k]) for k in ("signup_start","signup_end","event_start","event_end")]
    if now<times[0]: return "待开放报名"
    if now<times[1]: return "商家报名阶段"
    if now<times[2]: return "报名结束待开始"
    if now<times[3]: return "活动进行中"
    return "活动结束"

def migrate_workflow():
    with connect() as c:
        initialize_bindings(c)
        c.executescript("""
        CREATE TABLE IF NOT EXISTS venues(id INTEGER PRIMARY KEY, area_id INTEGER REFERENCES areas(id), district TEXT, street TEXT, name TEXT, source TEXT);
        """)
        if c.execute("SELECT 1 FROM community_config").fetchone(): return
        cols={r["name"] for r in c.execute("PRAGMA table_info(events)")}
        for col,typ in [("venue_id","INTEGER REFERENCES venues(id)"),("signup_start","TEXT"),("signup_end","TEXT"),("event_start","TEXT"),("event_end","TEXT")]:
            if col not in cols: c.execute(f"ALTER TABLE events ADD COLUMN {col} {typ}")
        if not c.execute("SELECT 1 FROM venues LIMIT 1").fetchone():
            seen=set()
            for r in c.execute("SELECT * FROM community_source_rows ORDER BY row_number").fetchall():
                v=json.loads(r["values_json"])
                name=v.get("居委会下辖小区","").strip()
                if not name: continue
                key=(v.get("区",""),v.get("街道","") or "未注明街道",name)
                if not key[0] or key in seen: continue
                seen.add(key)
                c.execute("INSERT INTO venues(area_id,district,street,name,source) VALUES(?,?,?,?,?)",(r["area_id"],*key,r["source"]))
            # Keep existing activities bound to their original community when no exact estate was recorded.
        for a in c.execute("SELECT a.*,m.district FROM areas a LEFT JOIN area_meta m ON m.area_id=a.id WHERE NOT EXISTS (SELECT 1 FROM venues v WHERE v.area_id=a.id)").fetchall():
            c.execute("INSERT INTO venues(area_id,district,street,name,source) VALUES(?,?,?,?,?)",(a["id"],a["district"] or "",a["street"],a["community"],"居委会名称代用"))
        for e in c.execute("SELECT * FROM events WHERE venue_id IS NULL OR signup_start IS NULL").fetchall():
            aid=e["area_id"]
            venue=None
            if e["venue_id"] is None:
                a=c.execute("SELECT a.*,m.district FROM areas a LEFT JOIN area_meta m ON m.area_id=a.id WHERE a.id=?",(aid,)).fetchone()
                if a:
                    venue=c.execute("SELECT id FROM venues WHERE area_id=? AND name=?",(aid,a["community"])).fetchone()
                    if not venue:
                        vid=c.execute("INSERT INTO venues(area_id,district,street,name,source) VALUES(?,?,?,?,?)",(aid,a["district"] or "",a["street"],a["community"],"原活动迁移")).lastrowid
                    else: vid=venue[0]
                else: continue
            else: vid=e["venue_id"]
            d=datetime.fromisoformat(e["date"])
            start=d.replace(hour=9,minute=0)
            end=d.replace(hour=17,minute=0)
            close=min(datetime.fromisoformat(e["deadline"]).replace(hour=18),start-timedelta(minutes=1))
            opening=min(close-timedelta(days=7),start-timedelta(days=14))
            c.execute("UPDATE events SET venue_id=?,signup_start=?,signup_end=?,event_start=?,event_end=? WHERE id=?",(vid,opening.isoformat(timespec="minutes"),close.isoformat(timespec="minutes"),start.isoformat(timespec="minutes"),end.isoformat(timespec="minutes"),e["id"]))

@contextmanager
def connect():
    c = sqlite3.connect(DB, timeout=15)
    c.row_factory = sqlite3.Row
    c.execute("PRAGMA foreign_keys=ON")
    try:
        with c:
            yield c
    finally:
        c.close()

def init():
    with connect() as c:
        c.executescript("""
        CREATE TABLE IF NOT EXISTS areas(id INTEGER PRIMARY KEY, city TEXT, street TEXT, community TEXT);
        CREATE TABLE IF NOT EXISTS merchants(id INTEGER PRIMARY KEY, name TEXT, category TEXT, contact TEXT, status TEXT);
        CREATE TABLE IF NOT EXISTS contracts(id INTEGER PRIMARY KEY, merchant_id INTEGER REFERENCES merchants(id), start TEXT, end TEXT, total INTEGER, adjustment INTEGER DEFAULT 0, held INTEGER DEFAULT 0, used INTEGER DEFAULT 0);
        CREATE TABLE IF NOT EXISTS events(id INTEGER PRIMARY KEY, title TEXT, area_id INTEGER REFERENCES areas(id), date TEXT, location TEXT, requirement TEXT, capacity INTEGER, deadline TEXT, status TEXT);
        CREATE TABLE IF NOT EXISTS bookings(id INTEGER PRIMARY KEY, event_id INTEGER REFERENCES events(id), merchant_id INTEGER REFERENCES merchants(id), contract_id INTEGER REFERENCES contracts(id), status TEXT, source TEXT, created TEXT, reason TEXT DEFAULT '');
        CREATE TABLE IF NOT EXISTS ledger(id INTEGER PRIMARY KEY, contract_id INTEGER REFERENCES contracts(id), booking_id INTEGER REFERENCES bookings(id), kind TEXT, delta INTEGER, before_value INTEGER, after_value INTEGER, reason TEXT, operator TEXT, time TEXT);
        CREATE TABLE IF NOT EXISTS logs(id INTEGER PRIMARY KEY, action TEXT, target TEXT, operator TEXT, time TEXT);
        CREATE TABLE IF NOT EXISTS staff(id INTEGER PRIMARY KEY, name TEXT, role TEXT);
        CREATE TABLE IF NOT EXISTS area_meta(area_id INTEGER PRIMARY KEY REFERENCES areas(id), district TEXT, address TEXT, source TEXT);
        CREATE TABLE IF NOT EXISTS community_config(source TEXT PRIMARY KEY, headers TEXT);
        CREATE TABLE IF NOT EXISTS community_links(row_number INTEGER PRIMARY KEY, venue_id INTEGER REFERENCES venues(id), formula INTEGER);
        CREATE TABLE IF NOT EXISTS event_places(event_id INTEGER PRIMARY KEY, community TEXT, street TEXT, name TEXT);
        CREATE TABLE IF NOT EXISTS community_source_rows(source TEXT, row_number INTEGER, area_id INTEGER REFERENCES areas(id), values_json TEXT, PRIMARY KEY(source,row_number));
        CREATE TABLE IF NOT EXISTS region_demo_fields(entity TEXT, entity_id INTEGER, field TEXT, note TEXT, PRIMARY KEY(entity,entity_id,field));
        CREATE TABLE IF NOT EXISTS venue_profiles(venue_id INTEGER PRIMARY KEY REFERENCES venues(id), address TEXT, households INTEGER, residents INTEGER, seniors INTEGER, low_income INTEGER, provenance TEXT);
        CREATE TABLE IF NOT EXISTS region_verifications(entity TEXT, entity_id INTEGER, field TEXT, value TEXT, url TEXT, published TEXT, checked TEXT, note TEXT, PRIMARY KEY(entity,entity_id,field));
        CREATE TABLE IF NOT EXISTS region_references(area_id INTEGER PRIMARY KEY, original_json TEXT);
        CREATE TABLE IF NOT EXISTS demo_users(id INTEGER PRIMARY KEY, nickname TEXT NOT NULL, source TEXT NOT NULL, status TEXT NOT NULL, created TEXT NOT NULL, last_seen TEXT NOT NULL);
        """)
        if not c.execute("SELECT 1 FROM demo_users LIMIT 1").fetchone():
            for i,n in enumerate(["小林","晨曦","小雨","阿宁","向日葵","小周","山茶","小陈"],1):
                c.execute("INSERT INTO demo_users VALUES(?,?,?,?,?,?)",(i,n,"小程序模拟","正常",day(-30-i),day(-i)))
        if "products" not in {r["name"] for r in c.execute("PRAGMA table_info(merchants)")}:
            c.execute("ALTER TABLE merchants ADD COLUMN products TEXT NOT NULL DEFAULT '[]'")
        if c.execute("SELECT COUNT(*) FROM areas").fetchone()[0]:
            return
        c.executemany("INSERT INTO areas VALUES(?,?,?,?)", [(1,"上海市","静安寺街道","南京西路社区"),(2,"上海市","江宁路街道","康定路社区"),(3,"上海市","曹家渡街道","武定西路社区"),(4,"上海市","静安寺街道","愚园路社区")])
        for i,(n,cat,products) in enumerate(PROFILES,1):
            c.execute("INSERT INTO merchants(id,name,category,contact,status,products) VALUES(?,?,?,?,?,?)",(i,n,cat,"演示联系人"+str(i),"正常",encode_products(products)))
            c.execute("INSERT INTO contracts VALUES(?,?,?,?,?,?,?,?)",(i,i,day(-90),day(275),200,0,0,0))
        titles = ["春日邻里便民市集","社区健康义诊专场","周末生活美学节","暖冬公益服务日","街区阅读分享会","邻里手作体验活动","社区年货惠民集市","乐龄健康咨询会"]
        for i,n in enumerate(titles,1):
            off = [3,5,8,12,-2,-5,16,20][i-1]
            c.execute("INSERT INTO events VALUES(?,?,?,?,?,?,?,?,?)",(i,n,(i-1)%4+1,day(off),["社区广场","邻里中心一楼","街区活动空间"][i%3],"签约商家，现场提供便民服务",12,day(off-1),"已发布"))
        bid=0
        for eid, mids, status in [(1,[1,2,3,4],"已确认"),(1,[5,6],"待审核"),(2,[3,7],"已确认"),(2,[8],"待审核"),(3,[2,9],"已确认"),(5,[1,4,6],"已核销"),(6,[2,5],"已核销")]:
            for mid in mids:
                bid+=1
                c.execute("INSERT INTO bookings VALUES(?,?,?,?,?,?,?,?)",(bid,eid,mid,mid,status,"商家报名",day(-1),""))
                if status in ("已确认","已核销"):
                    field = "held" if status=="已确认" else "used"
                    c.execute(f"UPDATE contracts SET {field}={field}+1 WHERE id=?",(mid,))
                    c.execute("INSERT INTO ledger(contract_id,booking_id,kind,delta,before_value,after_value,reason,operator,time) VALUES(?,?,?,?,?,?,?,?,?)",(mid,bid,"预占" if field=="held" else "核销",-1,200,199,"演示初始化","运营演示员",stamp()))
        c.executemany("INSERT INTO staff VALUES(?,?,?)",[(1,"运营演示员","运营管理员"),(2,"现场演示员","现场核销员")])
        c.execute("INSERT INTO logs(action,target,operator,time) VALUES(?,?,?,?)",("初始化","本地演示数据","运营演示员",stamp()))

def rows(c, sql):
    return [dict(r) for r in c.execute(sql)]

def import_community_seed():
    source=ROOT / "community_seed.json"
    if source.exists():
        data=json.loads(source.read_text(encoding="utf-8"))
    else:
        from tools.demo_fixtures import community_seed
        data=community_seed()
    migrate_workflow()
    import sys
    community_register.install(sys.modules[__name__],data)

def snapshot():
    with connect() as c:
        events=rows(c,"SELECT e.*, coalesce(a.street,v.street,h.street) AS street, coalesce(a.community,h.community) AS community, coalesce(v.name,h.name) AS venue_name FROM events e LEFT JOIN event_places h ON e.id=h.event_id LEFT JOIN areas a ON a.id=e.area_id LEFT JOIN venues v ON v.id=e.venue_id ORDER BY e.date DESC")
        for e in events: e["phase"]=phase(e)
        event_phases={e["id"]:e["phase"] for e in events}
        bookings=rows(c,"SELECT b.*, e.title, m.name, e.date FROM bookings b JOIN events e ON e.id=b.event_id JOIN merchants m ON m.id=b.merchant_id ORDER BY b.id DESC")
        for b in bookings:
            b["display_status"]="待运营处理" if b["status"] in ("已确认","待审核") and event_phases[b["event_id"]]=="活动结束" else b["status"]
        merchants=rows(c,"SELECT * FROM merchants")
        for merchant in merchants:
            merchant["products"]=json.loads(merchant["products"])
        return {
          "areas":rows(c,"SELECT a.*,m.district,m.address,m.source FROM areas a LEFT JOIN area_meta m ON m.area_id=a.id"),
          "merchants":merchants,
          "contracts":rows(c,"SELECT *, total+adjustment-held-used AS available FROM contracts"),
          "events":events,
          "venues":rows(c,"SELECT * FROM venues ORDER BY district,street,name"),
          "bookings":bookings,
          "ledger":rows(c,"SELECT l.*, m.name FROM ledger l JOIN contracts c ON c.id=l.contract_id JOIN merchants m ON m.id=c.merchant_id ORDER BY l.id DESC"),
          "logs":rows(c,"SELECT * FROM logs ORDER BY id DESC"),
          "staff":rows(c,"SELECT * FROM staff")
          ,"users":rows(c,"SELECT * FROM demo_users ORDER BY id")
          ,"community_columns":json.loads(c.execute("SELECT headers FROM community_config").fetchone()[0]) if c.execute("SELECT 1 FROM community_config").fetchone() else []
          ,"community_rows":rows(c,"SELECT * FROM community_source_rows LEFT JOIN community_links USING(row_number) ORDER BY source,row_number")
          ,"region_notes":rows(c,"SELECT * FROM region_demo_fields")
          ,"venue_profiles":rows(c,"SELECT * FROM venue_profiles")
          ,"region_verifications":rows(c,"SELECT * FROM region_verifications")
        }

def action(p):
    op=p.get("action")
    with connect() as c:
        c.execute("BEGIN IMMEDIATE")
        def one(table, id):
            r=c.execute(f"SELECT * FROM {table} WHERE id=?",(int(id),)).fetchone()
            if not r: raise ValueError("记录不存在")
            return r
        def log(label,target):
            c.execute("INSERT INTO logs(action,target,operator,time) VALUES(?,?,?,?)",(label,str(target),"运营演示员",stamp()))
        def movement(cid,bid,kind,held=0,used=0,adj=0,reason=""):
            con=one("contracts",cid)
            before=con["total"]+con["adjustment"]-con["held"]-con["used"]
            after=before+adj-held-used
            if after<0 or con["held"]+held<0 or con["used"]+used<0: raise ValueError("权益余额不足或状态异常")
            c.execute("UPDATE contracts SET held=held+?,used=used+?,adjustment=adjustment+? WHERE id=?",(held,used,adj,cid))
            c.execute("INSERT INTO ledger(contract_id,booking_id,kind,delta,before_value,after_value,reason,operator,time) VALUES(?,?,?,?,?,?,?,?,?)",(cid,bid,kind,after-before,before,after,reason,"运营演示员",stamp()))
        if op in ("event_create","event_edit","event_copy"):
            if op=="event_copy":
                e=one("events",p["id"])
                vals=(e["title"]+"（副本）",e["area_id"],e["date"],e["location"],e["requirement"],e["capacity"],e["deadline"],"草稿")
                timing=(e["venue_id"],e["signup_start"],e["signup_end"],e["event_start"],e["event_end"])
            else:
                v=one("venues",p["venue_id"])
                ts=[datetime.fromisoformat(p[k]) for k in ("signup_start","signup_end","event_start","event_end")]
                if not ts[0]<ts[1]<ts[2]<ts[3]: raise ValueError("报名、确认及活动时间须依次递增")
                times=[t.isoformat(timespec="minutes") for t in ts]
                title=p.get("title","").strip() or v["name"]+" "+ts[2].strftime("%Y-%m-%d")
                vals=(title,v["area_id"],times[2][:10],p.get("location","").strip() or v["name"],p.get("requirement",""),int(p["capacity"]),times[1][:10],p.get("status","草稿"))
                timing=(v["id"],*times)
                if vals[5]<1 or vals[7] not in ("草稿","已发布"): raise ValueError("请检查活动信息")
            if op=="event_edit":
                e=one("events",p["id"])
                if e["status"]=="已取消": raise ValueError("已取消活动不可编辑")
                if e["status"]=="已发布" and phase(e)!="待开放报名":
                    old=(e["venue_id"],e["signup_start"],e["signup_end"],e["event_start"],e["event_end"])
                    if timing!=old or vals[7]!=e["status"]: raise ValueError("报名开始后不可修改小区、时间或发布状态")
                count=c.execute("SELECT COUNT(*) FROM bookings WHERE event_id=? AND status IN ('待审核','已确认','已核销','缺席')",(e["id"],)).fetchone()[0]
                if vals[5]<count: raise ValueError("名额不能少于已确认人数")
                c.execute("UPDATE events SET title=?,area_id=?,date=?,location=?,requirement=?,capacity=?,deadline=?,status=?,venue_id=?,signup_start=?,signup_end=?,event_start=?,event_end=? WHERE id=?",(*vals,*timing,e["id"]))
            else:
                c.execute("INSERT INTO events(title,area_id,date,location,requirement,capacity,deadline,status,venue_id,signup_start,signup_end,event_start,event_end) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)",(*vals,*timing))
            log("活动维护",vals[0])
        elif op in ("publish","event_cancel"):
            e=one("events",p["id"])
            if op=="publish":
                if e["status"]!="草稿": raise ValueError("仅草稿可以发布")
                c.execute("UPDATE events SET status='已发布' WHERE id=?",(e["id"],))
            else:
                if e["status"]=="已取消": raise ValueError("活动已取消")
                if phase(e) in ("活动进行中","活动结束"): raise ValueError("活动开始后不可取消")
                for b in c.execute("SELECT * FROM bookings WHERE event_id=? AND status IN ('待审核','已确认')",(e["id"],)).fetchall():
                    if b["status"]=="已确认": movement(b["contract_id"],b["id"],"释放",held=-1,reason="活动取消")
                    c.execute("UPDATE bookings SET status='已取消',reason='活动取消' WHERE id=?",(b["id"],))
                c.execute("UPDATE events SET status='已取消' WHERE id=?",(e["id"],))
            log(op,e["title"])
        elif op=="book":
            e=one("events",p["event_id"]); m=one("merchants",p["merchant_id"])
            if phase(e)!="商家报名阶段": raise ValueError("当前不在商家报名阶段")
            if m["status"]!="正常": raise ValueError("商家签约状态异常")
            con=c.execute("SELECT * FROM contracts WHERE merchant_id=? AND start<=? AND end>=? ORDER BY end LIMIT 1",(m["id"],e["date"],e["date"])).fetchone()
            if not con or con["total"]+con["adjustment"]-con["held"]-con["used"]<1: raise ValueError("合同无效或权益不足")
            if c.execute("SELECT 1 FROM bookings WHERE event_id=? AND merchant_id=? AND status IN ('待审核','已确认','已核销','缺席')",(e["id"],m["id"])).fetchone(): raise ValueError("该商家已报名此活动")
            count=c.execute("SELECT COUNT(*) FROM bookings WHERE event_id=? AND status IN ('待审核','已确认','已核销','缺席')",(e["id"],)).fetchone()[0]
            if count>=e["capacity"]: raise ValueError("活动报名名额已满")
            c.execute("INSERT INTO bookings(event_id,merchant_id,contract_id,status,source,created) VALUES(?,?,?,'待审核',?,?)",(e["id"],m["id"],con["id"],"运营代报名" if p.get("source")=="运营代报名" else "商家报名",stamp()))
            log("提交报名",m["name"])
        elif op in ("approve","reject","cancel","redeem","undo","absent"):
            b=one("bookings",p["id"]); s=b["status"]; cid=b["contract_id"]; bid=b["id"]
            reason=p.get("reason","").strip()
            if op=="approve":
                if s!="待审核": raise ValueError("仅待审核报名可通过")
                e=one("events",b["event_id"]); m=one("merchants",b["merchant_id"])
                if phase(e) not in ("商家报名阶段","报名结束待开始"): raise ValueError("仅活动开始前可审核通过")
                con=one("contracts",cid)
                count=c.execute("SELECT COUNT(*) FROM bookings WHERE event_id=? AND status IN ('已确认','已核销','缺席')",(e["id"],)).fetchone()[0]
                if e["status"]!="已发布" or count>=e["capacity"] or m["status"]!="正常" or not con["start"]<=e["date"]<=con["end"]: raise ValueError("活动名额不足或合同状态异常")
                movement(cid,bid,"预占",held=1,reason="审核通过"); new="已确认"
            elif op=="reject":
                if s!="待审核": raise ValueError("仅待审核报名可拒绝")
                if one("events",b["event_id"])["status"]!="已发布": raise ValueError("仅已发布活动的报名可拒绝")
                new="已拒绝"; reason=reason or "运营审核未通过"
            elif op=="cancel":
                if s not in ("待审核","已确认"): raise ValueError("当前状态不可取消")
                if phase(one("events",b["event_id"])) not in ("商家报名阶段","报名结束待开始"): raise ValueError("活动开始后请由运营处理到场情况")
                if s=="已确认": movement(cid,bid,"释放",held=-1,reason=reason or "取消报名")
                new="已取消"
            elif op=="redeem":
                if s!="已确认": raise ValueError("仅已确认报名可核销")
                event_phase=phase(one("events",b["event_id"]))
                if event_phase not in ("活动进行中","活动结束"): raise ValueError("活动开始后方可核销")
                if event_phase=="活动结束" and not reason: raise ValueError("补核销须填写原因")
                reason=reason or "运营现场核销"
                movement(cid,bid,"核销",held=-1,used=1,reason=reason)
                new="已核销"
            elif op=="undo":
                if s!="已核销" or not reason: raise ValueError("撤销核销须填写原因")
                movement(cid,bid,"撤销核销",held=1,used=-1,reason=reason); new="已确认"
            else:
                if s!="已确认": raise ValueError("仅已确认报名可标记缺席")
                if phase(one("events",b["event_id"])) not in ("活动进行中","活动结束"): raise ValueError("活动开始后方可标记缺席")
                movement(cid,bid,"缺席释放",held=-1,reason=reason or "演示规则：缺席不扣次"); new="缺席"
            c.execute("UPDATE bookings SET status=?,reason=? WHERE id=?",(new,reason,bid))
            log(new,bid)
        elif op=="merchant":
            name=p["name"].strip()
            if not name or not p["category"].strip(): raise ValueError("请填写商家名称和类别")
            if p.get("id"):
                one("merchants",p["id"])
                c.execute("UPDATE merchants SET name=?,category=?,contact=?,status=? WHERE id=?",(name,p["category"],p.get("contact",""),p.get("status","正常"),p["id"]))
                if "products" in p:
                    c.execute("UPDATE merchants SET products=? WHERE id=?",(encode_products(p["products"]),p["id"]))
            else:
                if int(p["total"])<1 or p["start"]>p["end"]: raise ValueError("合同信息无效")
                mid=c.execute("INSERT INTO merchants(name,category,contact,status) VALUES(?,?,?,'正常')",(name,p["category"],p.get("contact",""))).lastrowid
                c.execute("UPDATE merchants SET products=? WHERE id=?",(encode_products(p.get("products",[])),mid))
                c.execute("INSERT INTO contracts(merchant_id,start,end,total) VALUES(?,?,?,?)",(mid,p["start"],p["end"],int(p["total"])))
            log("商家维护",name)
        elif op=="user_status":
            one("demo_users",p["id"])
            if p.get("status") not in ("正常","停用"): raise ValueError("用户状态无效")
            c.execute("UPDATE demo_users SET status=? WHERE id=?",(p["status"],p["id"]))
            log("用户状态调整",p["id"])
        elif op=="adjust":
            if not p.get("reason","").strip() or int(p["delta"])==0: raise ValueError("请填写非零调整次数及原因")
            movement(int(p["id"]),None,"人工调整",adj=int(p["delta"]),reason=p["reason"]); log("权益调整",p["id"])
        elif op=="contract":
            one("merchants",p["merchant_id"])
            if p["start"]>p["end"] or int(p["total"])<1: raise ValueError("合同信息无效")
            if c.execute("SELECT 1 FROM contracts WHERE merchant_id=? AND start<=? AND end>=?",(p["merchant_id"],p["end"],p["start"])).fetchone(): raise ValueError("合同周期重叠")
            c.execute("INSERT INTO contracts(merchant_id,start,end,total) VALUES(?,?,?,?)",(p["merchant_id"],p["start"],p["end"],int(p["total"])))
            log("新增合同",p["merchant_id"])
        elif op=="community_row":
            log("维护社区清单",community_register.edit(c,p))
        elif op=="area":
            if not all(p.get(k,"").strip() for k in ("city","street","community")): raise ValueError("请填写完整区域")
            if p.get("id"):
                old=one("areas",p["id"])
                if any(old[k]!=p[k] for k in ("city","street","community")):
                    c.execute("DELETE FROM region_verifications WHERE entity='area' AND entity_id=?",(old["id"],))
                    c.execute("""DELETE FROM region_verifications WHERE entity='venue' AND entity_id IN
                        (SELECT id FROM venues WHERE area_id=? AND source IN ('居委会名称代用','政府名录·居委辖区代用'))""",(old["id"],))
                    c.execute("UPDATE area_meta SET address='' WHERE area_id=?",(old["id"],))
                c.execute("UPDATE areas SET city=?,street=?,community=? WHERE id=?",(p["city"],p["street"],p["community"],p["id"]))
            else: c.execute("INSERT INTO areas(city,street,community) VALUES(?,?,?)",(p["city"],p["street"],p["community"]))
            log("区域维护",p["community"])
        elif op=="venue":
            a=one("areas",p["area_id"])
            name=p.get("name","").strip()
            if not name: raise ValueError("请填写小区名称")
            if c.execute("SELECT 1 FROM venues WHERE area_id=? AND name=?",(a["id"],name)).fetchone(): raise ValueError("该居委会下已有同名小区")
            meta=c.execute("SELECT district FROM area_meta WHERE area_id=?",(a["id"],)).fetchone()
            c.execute("INSERT INTO venues(area_id,district,street,name,source) VALUES(?,?,?,?,?)",(a["id"],meta[0] if meta else "",a["street"],name,"手工维护"))
            log("新增小区",name)
        elif op=="staff":
            if not p.get("name","").strip(): raise ValueError("请填写人员姓名")
            if p.get("role") not in ("运营管理员","现场核销员"): raise ValueError("人员角色无效")
            if p.get("id"):
                one("staff",p["id"])
                c.execute("UPDATE staff SET name=?,role=? WHERE id=?",(p["name"],p["role"],p["id"]))
            else:
                c.execute("INSERT INTO staff(name,role) VALUES(?,?)",(p["name"],p["role"]))
            log("人员维护",p["name"])
        else: raise ValueError("未知操作")
    return {"ok":True}

class Handler(BaseHTTPRequestHandler):
    def send(self, code, data, typ="application/json; charset=utf-8"):
        if not isinstance(data,bytes): data=json.dumps(data,ensure_ascii=False).encode()
        self.send_response(code); self.send_header("Content-Type",typ); self.send_header("Content-Length",str(len(data))); self.end_headers(); self.wfile.write(data)
    def do_GET(self):
        u=urlparse(self.path)
        if u.path=="/api/identities":
            with connect() as c:
                return self.send(200, {"phones": [item["phone"] for item in identities(c)]})
        if u.path=="/api/identity":
            q=parse_qs(u.query)
            try:
                with connect() as c:
                    return self.send(200, identity_result(c,q.get("phone",[None])[0],q.get("role",[None])[0]))
            except ValueError as error:
                return self.send(400, {"error":str(error)})
        if u.path=="/api/previews": return self.send(200,preview_status())
        if u.path=="/api/state": return self.send(200,snapshot())
        if u.path=="/api/export":
            data=snapshot(); q=parse_qs(u.query); kind=q.get("kind",["bookings"])[0]
            if kind not in ("bookings","ledger","logs"): return self.send(400,{"error":"未知导出类型"})
            records=data[kind]
            if q.get("event"): records=[r for r in records if str(r.get("event_id"))==q["event"][0]]
            if q.get("merchant"): records=[r for r in records if str(r.get("merchant_id"))==q["merchant"][0]]
            if q.get("start"): records=[r for r in records if str(r.get("date",r.get("time","")))[:10]>=q["start"][0]]
            if q.get("end"): records=[r for r in records if str(r.get("date",r.get("time","")))[:10]<=q["end"][0]]
            out=io.StringIO()
            if records:
                w=csv.DictWriter(out,fieldnames=records[0].keys()); w.writeheader(); w.writerows(records)
            self.send_response(200); self.send_header("Content-Type","text/csv; charset=utf-8"); self.send_header("Content-Disposition",f'attachment; filename="{kind}.csv"'); self.end_headers(); self.wfile.write(out.getvalue().encode("utf-8-sig")); return
        files={"/":("index.html","text/html"),"/app.js":("app.js","text/javascript"),"/style.css":("style.css","text/css"),
               "/vendor/leaflet/leaflet.js":("vendor/leaflet/leaflet.js","text/javascript"),
               "/vendor/leaflet/leaflet.css":("vendor/leaflet/leaflet.css","text/css"),
               "/map-locations.json":("map-locations.json","application/json"),**PREVIEW_FILES}
        if u.path in files:
            f,t=files[u.path]
            if f=="map-locations.json" and not (ROOT/f).exists(): f="map-locations.example.json"
            return self.send(200,(ROOT/f).read_bytes(),t+"; charset=utf-8")
        self.send(404,{"error":"页面不存在"})
    def do_POST(self):
        if self.path!="/api/action": return self.send(404,{"error":"页面不存在"})
        try:
            p=json.loads(self.rfile.read(int(self.headers.get("Content-Length",0))))
            self.send(200,action(p))
        except (ValueError,KeyError,TypeError,sqlite3.Error) as e: self.send(400,{"error":str(e)})

if __name__=="__main__":
    import argparse
    import webbrowser
    parser=argparse.ArgumentParser(description="邻聚本地演示服务")
    parser.add_argument("--port",type=int,default=8765,help="本地服务端口")
    parser.add_argument("--open-browser",action="store_true",help="启动后打开管理后台")
    args=parser.parse_args()
    init()
    import_community_seed()
    server=ThreadingHTTPServer(("127.0.0.1",args.port),Handler)
    address=f"http://127.0.0.1:{args.port}/"
    print(f"本地演示系统 {address}",flush=True)
    if args.open_browser:
        webbrowser.open(address)
    try:
        server.serve_forever()
    finally:
        server.server_close()
