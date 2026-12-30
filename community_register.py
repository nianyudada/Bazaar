"""Local community register. One editable record per workbook row."""
import json
import sqlite3
from contextlib import closing
from datetime import datetime
from decimal import Decimal, InvalidOperation

ADDRESS = "小区地址（核实补全）"
NAME = "居委会下辖小区"


def save_row(c, source, number, values, formula=False, old=None):
    v = values
    district, street, committee, name = (v.get(k, "").strip() for k in ("区","街道","居委会",NAME))
    if not (committee or name):
        raise ValueError("请填写居委会或下辖小区")
    if formula:
        try:
            people = Decimal(v.get("社区总户数") or "0") * Decimal(v.get("倍数") or "0")
            if not people.is_finite() or abs(people.adjusted()) > 30:
                raise ValueError("人数超出范围")
            v["社区总人数"] = format(people.normalize(), "f")
        except InvalidOperation:
            raise ValueError("户数和倍数应为数字")
    aid = None
    if committee:
        match = c.execute("""SELECT a.id FROM areas a JOIN area_meta m ON m.area_id=a.id
            WHERE m.district=? AND a.street=? AND a.community=?""",(district,street,committee)).fetchone()
        if match:
            aid = match[0]
        else:
            aid = c.execute("INSERT INTO areas(city,street,community) VALUES('上海市',?,?)",(street,committee)).lastrowid
            c.execute("INSERT INTO area_meta VALUES(?,?,?,?)",(aid,district,v.get("居委会地址",""),source))
    vid = old["venue_id"] if old else None
    if vid:
        c.execute("DELETE FROM region_verifications WHERE entity='venue' AND entity_id=?",(vid,))
        if not name:
            if c.execute("SELECT 1 FROM events WHERE venue_id=?",(vid,)).fetchone():
                raise ValueError("有活动关联的小区不能清空名称")
            c.execute("DELETE FROM community_links WHERE row_number=?",(number,))
            c.execute("DELETE FROM venues WHERE id=?",(vid,))
            vid = None
        else:
            c.execute("UPDATE venues SET area_id=?,district=?,street=?,name=? WHERE id=?",(aid,district,street,name,vid))
            c.execute("UPDATE events SET area_id=? WHERE venue_id=?",(aid,vid))
    elif name:
        vid = c.execute("INSERT INTO venues(area_id,district,street,name,source) VALUES(?,?,?,?,?)",
                        (aid,district,street,name,source)).lastrowid
    if vid:
        address = v.get(ADDRESS,"").strip()
        if address.startswith("上海市"+district) and not any(word in address for word in ("待核","未确认","未明确","需核","疑似","待确认")):
            c.execute("""INSERT INTO region_verifications(entity,entity_id,field,value,note)
                         VALUES('venue',?,'estate_address',?,?)""",(vid,address,f"{source} 第 {number} 行"))
    c.execute("INSERT OR REPLACE INTO community_source_rows VALUES(?,?,?,?)",
              (source,number,aid,json.dumps(v,ensure_ascii=False)))
    c.execute("INSERT OR REPLACE INTO community_links VALUES(?,?,?)",(number,vid,int(formula)))
    if old:
        if old["area_id"] and old["area_id"] != aid:
            c.execute("""DELETE FROM area_meta WHERE area_id=? AND NOT EXISTS
                (SELECT 1 FROM community_source_rows WHERE area_id=area_meta.area_id)
                AND NOT EXISTS (SELECT 1 FROM events WHERE area_id=area_meta.area_id)
                AND NOT EXISTS (SELECT 1 FROM venues WHERE area_id=area_meta.area_id)""",(old["area_id"],))
            c.execute("DELETE FROM areas WHERE id=? AND NOT EXISTS (SELECT 1 FROM area_meta WHERE area_id=areas.id)",(old["area_id"],))
        if aid and v.get("居委会地址") != json.loads(old["values_json"]).get("居委会地址"):
            c.execute("UPDATE area_meta SET address=? WHERE area_id=?",(v.get("居委会地址",""),aid))
    return aid,vid


def edit(c, payload):
    config = c.execute("SELECT * FROM community_config").fetchone()
    keys = json.loads(config["headers"])
    values = payload["values"]
    if set(values)!=set(keys) or not all(isinstance(v,str) for v in values.values()):
        raise ValueError("请按社区清单表头填写")
    number = payload.get("number")
    old = None
    if number is not None:
        old = c.execute("SELECT * FROM community_source_rows JOIN community_links USING(row_number) WHERE row_number=?",(number,)).fetchone()
        if not old:
            raise ValueError("清单记录不存在")
    else:
        number = c.execute("SELECT max(row_number)+1 FROM community_source_rows").fetchone()[0]
    save_row(c,config["source"],number,values,bool(old and old["formula"]),old)
    return number


def install(app, data):
    with app.connect() as c:
        if c.execute("SELECT 1 FROM community_config").fetchone():
            return
        if not data["records"] or len(data["columns"])!=18:
            raise ValueError("社区清单为空或列数不符")
        backup = app.DB.with_name("local-demo-before-register-"+datetime.now().strftime("%Y%m%d-%H%M%S-%f")+".sqlite3")
        with closing(sqlite3.connect(backup)) as dest:
            c.backup(dest)
        c.execute("BEGIN IMMEDIATE")
        events=c.execute("""SELECT e.id,a.community,a.street,v.district,v.name FROM events e
            LEFT JOIN areas a ON e.area_id=a.id LEFT JOIN venues v ON e.venue_id=v.id""").fetchall()
        c.execute("UPDATE events SET area_id=NULL,venue_id=NULL")
        for table in ("region_references","region_verifications","region_demo_fields","venue_profiles",
                      "community_source_rows","venues","area_meta","areas"):
            c.execute("DELETE FROM "+table)
        for row in data["records"]:
            n=row["source_row"]
            save_row(c,data["source"],n,row["values"],n in data["formulas"])
        for e in events:
            matches=c.execute("SELECT id,area_id FROM venues WHERE district=? AND name=?",(e["district"],e["name"])).fetchall()
            aid=vid=None
            if len(matches)==1:
                vid,aid=matches[0]
            else:
                areas=c.execute("""SELECT id FROM areas JOIN area_meta ON id=area_id
                    WHERE district=? AND community=?""",(e["district"],e["community"])).fetchall()
                if len(areas)==1:
                    aid=areas[0][0]
                c.execute("INSERT INTO event_places VALUES(?,?,?,?)",(e["id"],e["community"],e["street"],e["name"]))
            c.execute("UPDATE events SET area_id=?,venue_id=? WHERE id=?",(aid,vid,e["id"]))
        c.execute("INSERT INTO community_config VALUES(?,?)",(data["source"],json.dumps(data["columns"],ensure_ascii=False)))
        if c.execute("PRAGMA foreign_key_check").fetchall():
            raise ValueError("社区迁移关联检查失败")
        print("已备份",backup.name,"清单行数",len(data["records"]))
