"""Check local business consistency and sourced regional evidence."""
from collections import Counter
import app

s=app.snapshot()
v=s["region_verifications"]
names=[r for r in v if r["entity"]=="area" and r["field"]=="name"]
addresses=[r for r in v if r["entity"]=="area" and r["field"]=="office_address"]
assert all(r["url"].startswith("https://") and r["published"] for r in v)
assert all(a["address"]==next((r["value"] for r in addresses if r["entity_id"]==a["id"]),"")
           for a in s["areas"] if a["source"] and a["source"].endswith(".xlsx"))
for e in s["events"]:
    b=[x for x in s["bookings"] if x["event_id"]==e["id"] and x["status"] in ("待审核","已确认","已核销","缺席")]
    assert len(b)<=e["capacity"]
    assert len({x["merchant_id"] for x in b})==len(b)
for c in s["contracts"]:
    b=[x for x in s["bookings"] if x["contract_id"]==c["id"]]
    assert c["held"]==sum(x["status"]=="已确认" for x in b)
    assert c["used"]==sum(x["status"]=="已核销" for x in b)
print("居委名称有来源",len(names),"办公地址有来源",len(addresses))
print("活动阶段",dict(Counter(e["phase"] for e in s["events"])))
print("名额、权益和区域来源检查通过")
