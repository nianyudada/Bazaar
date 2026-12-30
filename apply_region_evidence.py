"""Apply sourced regional evidence. Never infer an address or a jurisdiction."""
import argparse
import json
import sqlite3
from datetime import datetime
from pathlib import Path
import app


def ensure(c):
    c.executescript("""
    CREATE TABLE IF NOT EXISTS region_verifications(
      entity TEXT, entity_id INTEGER, field TEXT, value TEXT, url TEXT,
      published TEXT, checked TEXT, note TEXT,
      PRIMARY KEY(entity,entity_id,field));
    CREATE TABLE IF NOT EXISTS region_references(
      area_id INTEGER PRIMARY KEY, original_json TEXT);
    """)


def apply():
    with app.connect() as db:
        if db.execute("SELECT 1 FROM sqlite_master WHERE name='community_config'").fetchone() and db.execute("SELECT 1 FROM community_config").fetchone():
            return
    evidence=json.loads((app.ROOT/"official_region_evidence.json").read_text(encoding="utf-8"))
    update_file=app.ROOT/"official_region_updates.json"
    updates=json.loads(update_file.read_text(encoding="utf-8")) if update_file.exists() else []
    updates={(u["district"],u["original_street"],u["original_name"]):u for u in updates}
    additions_file=app.ROOT/"official_region_additions.json"
    if additions_file.exists():
        evidence["areas"].extend(dict(x,address_kind="public") for x in json.loads(additions_file.read_text(encoding="utf-8")))
    with app.connect() as c:
        ensure(c)
        c.execute("BEGIN IMMEDIATE")
        for m in c.execute("SELECT * FROM area_meta WHERE source LIKE '%.xlsx'").fetchall():
            if not c.execute("SELECT 1 FROM region_references WHERE area_id=?",(m["area_id"],)).fetchone():
                c.execute("INSERT INTO region_references VALUES(?,?)",(m["area_id"],json.dumps(dict(m),ensure_ascii=False)))
                c.execute("UPDATE area_meta SET address='' WHERE area_id=?",(m["area_id"],))
        def record(entity, ident, field, value, url, published, note):
            c.execute("INSERT OR REPLACE INTO region_verifications VALUES(?,?,?,?,?,?,?,?)",
                (entity,ident,field,value,url,published,evidence["checked"],note))
        for x in evidence["areas"]:
            x=dict(x)
            u=updates.get((x["district"],x["original_street"],x["original_name"]))
            if u:
                x.update(official_name=u["name"],roster_url=u["url"],roster_date=u["date"],
                         office={"address":u["address"],"url":u["url"],"date":u["date"]})
            candidates=c.execute("""SELECT a.id FROM areas a JOIN area_meta m ON m.area_id=a.id
              WHERE a.city='上海市' AND m.district=? AND a.community=? AND a.street IN (?,?)""",
              (x["district"],x["original_name"],x["original_street"],x["street"])).fetchall()
            if len(candidates)!=1: continue
            aid=candidates[0][0]
            c.execute("UPDATE areas SET street=? WHERE id=?",(x["street"],aid))
            published="2026-05-13" if "171362.html" in x["roster_url"] else x["roster_date"]
            record("area",aid,"name",x["official_name"],x["roster_url"],published,"政府公开名录中的名称")
            record("area",aid,"street",x["street"],x["roster_url"],published,"政府公开名录中的所属街镇")
            if x["office"]:
                o=x["office"]
                if x.get("address_kind")=="public":
                    record("area",aid,"public_address",o["address"],o["url"],o["date"],"居民区公开地址（用途及现状待复核）")
                else:
                    c.execute("UPDATE area_meta SET address=? WHERE area_id=?",(o["address"],aid))
                    record("area",aid,"office_address",o["address"],o["url"],o["date"],"居委办公地址")
            c.execute("UPDATE venues SET street=? WHERE area_id=? AND (street='' OR street='未注明街道')",(x["street"],aid))
            # A committee jurisdiction can be selected as an explicitly labelled fallback.
            name=x["original_name"]
            v=c.execute("SELECT id FROM venues WHERE area_id=? AND name=? AND source IN ('居委会名称代用','政府名录·居委辖区代用') LIMIT 1",(aid,name)).fetchone()
            vid=v[0] if v else c.execute(
                "INSERT INTO venues(area_id,district,street,name,source) VALUES(?,?,?,?,?)",
                (aid,x["district"],x["street"],name,"政府名录·居委辖区代用")).lastrowid
            record("venue",vid,"name",name,x["roster_url"],published,"居委辖区名称代用，非独立小区核验")
            if x["office"]:
                o=x["office"]
                if x.get("address_kind")=="public":
                    record("venue",vid,"public_address",o["address"],o["url"],o["date"],"居民区公开地址，现状待复核")
                else:
                    record("venue",vid,"office_address",o["address"],o["url"],o["date"],"居委办公地址，非小区门牌")
        for x in evidence["venues"]:
            matches=c.execute("SELECT id FROM venues WHERE district=? AND street=? AND name=?",
                              (x["district"],x["street"],x["name"])).fetchall()
            if len(matches)!=1: continue
            vid=matches[0][0]
            record("venue",vid,"name",x["name"],x["url"],x["date"],"政府公开表中的小区名称")
            record("venue",vid,"office_address",x["office_address"],x["url"],x["date"],
                   "该小区对应办公点，非小区门牌地址")
        estate_file=app.ROOT/"official_estate_addresses.json"
        estates=json.loads(estate_file.read_text(encoding="utf-8")) if estate_file.exists() else []
        def street_key(s):
            return (s or "").replace(" ","").removesuffix("街道").removesuffix("镇")
        for x in estates:
            matches=[v for v in c.execute("SELECT * FROM venues WHERE district=? AND name=?",
                                          (x["district"],x["name"]))
                     if street_key(v["street"])==street_key(x["street"])]
            if len(matches)!=1: continue
            vid=matches[0]["id"]
            record("venue",vid,"estate_name",x["name"],x["url"],x["date"],"政府公布的小区名称（历史资料）")
            record("venue",vid,"estate_address",x["address"],x["url"],x["date"],"小区地址（2018 年公布，现状待复核）")


def restore():
    backups=sorted(app.ROOT.glob("local-demo-before-regeneration-*.sqlite3"))
    if not backups: raise ValueError("找不到模拟补充前的备份")
    baseline=backups[-1]
    safety=app.ROOT/("local-demo-before-region-correction-"+datetime.now().strftime("%Y%m%d-%H%M%S-%f")+".sqlite3")
    with sqlite3.connect(app.DB) as src, sqlite3.connect(safety) as dst: src.backup(dst)
    with sqlite3.connect(baseline) as old:
        old.row_factory=sqlite3.Row
        areas=[dict(r) for r in old.execute("SELECT * FROM areas")]
        meta=[dict(r) for r in old.execute("SELECT * FROM area_meta")]
        venues=[dict(r) for r in old.execute("SELECT * FROM venues")]
    with app.connect() as c:
        ensure(c)
        c.execute("BEGIN IMMEDIATE")
        c.execute("DELETE FROM region_verifications")
        c.execute("DELETE FROM region_demo_fields")
        c.execute("DELETE FROM venue_profiles")
        c.execute("UPDATE events SET area_id=NULL")
        c.execute("UPDATE venues SET area_id=NULL")
        c.execute("DELETE FROM area_meta")
        c.execute("DELETE FROM region_references")
        for a in areas:
            c.execute("UPDATE areas SET city=?,street=?,community=? WHERE id=?",
                      (a["city"],a["street"],a["community"],a["id"]))
        for v in venues:
            c.execute("UPDATE venues SET area_id=?,district=?,street=?,name=?,source=? WHERE id=?",
                (v["area_id"],v["district"],v["street"],v["name"],v["source"],v["id"]))
        c.execute("UPDATE events SET area_id=(SELECT area_id FROM venues WHERE id=events.venue_id)")
        ids=[a["id"] for a in areas]
        c.execute("DELETE FROM areas WHERE id NOT IN ("+",".join("?" for _ in ids)+")",ids)
        for m in meta:
            c.execute("INSERT INTO region_references VALUES(?,?)",(m["area_id"],json.dumps(m,ensure_ascii=False)))
            c.execute("INSERT INTO area_meta VALUES(?,?,?,?)",(m["area_id"],m["district"],"",m["source"]))
    apply()
    print("已撤回模拟区域补充。备份",safety.name)


if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--restore-before-regeneration",action="store_true")
    args=p.parse_args()
    if args.restore_before_regeneration: restore()
    else: apply()
