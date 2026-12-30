"""Local business identity display fixtures. No WeChat login is performed."""

ROLES = {
    "user": ("普通用户", "/user-preview"),
    "merchant": ("商家", "/merchant"),
    "operator": ("运营人员", "/operator-preview"),
}


def initialize_bindings(connection):
    exists = connection.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name='demo_identity_bindings'"
    ).fetchone()
    if exists:
        return
    connection.execute("""CREATE TABLE demo_identity_bindings(
        phone TEXT, role TEXT, business_id INTEGER, PRIMARY KEY(phone,role))""")
    users = [r["id"] for r in connection.execute("SELECT id FROM demo_users WHERE status='正常' ORDER BY id")]
    merchants = [r["id"] for r in connection.execute("SELECT id FROM merchants WHERE status='正常' ORDER BY id")]
    staff = [r["id"] for r in connection.execute("SELECT id FROM staff ORDER BY id")]
    for index, uid in enumerate(users):
        phone = f"000000000{index + 1:02d}"
        bindings = {"user": uid}
        if index < 2 and index < len(merchants):
            bindings["merchant"] = merchants[index]
        if index == 0 and staff:
            bindings["operator"] = staff[0]
        connection.executemany("INSERT INTO demo_identity_bindings VALUES(?,?,?)",
                               [(phone, role, bid) for role, bid in bindings.items()])


def identities(connection):
    available = {
        "user": {r["id"] for r in connection.execute("SELECT id FROM demo_users WHERE status='正常'")},
        "merchant": {r["id"] for r in connection.execute("SELECT id FROM merchants WHERE status='正常'")},
        "operator": {r["id"] for r in connection.execute("SELECT id FROM staff")},
    }
    grouped = {}
    for row in connection.execute("SELECT * FROM demo_identity_bindings ORDER BY phone"):
        if row["role"] in available and row["business_id"] in available[row["role"]]:
            grouped.setdefault(row["phone"], {})[row["role"]] = row["business_id"]
    return [{"phone": phone, "bindings": {role: bindings[role] for role in ROLES if role in bindings}}
            for phone, bindings in grouped.items() if "user" in bindings]


def identity_result(connection, phone=None, role=None):
    fixtures = identities(connection)
    if phone is None:
        if not fixtures:
            return {"identities": []}
        phone = fixtures[0]["phone"]
    record = next((item for item in fixtures if item["phone"] == phone), None)
    if record is None:
        raise ValueError("未找到演示手机号")
    bindings = record["bindings"]
    default = "user"
    selected = role or default
    if selected not in bindings:
        raise ValueError("该手机号未关联此业务身份")
    return {
        "phone": phone, "defaultRole": default, "currentRole": selected,
        "roles": [{"key": key, "label": ROLES[key][0], "path": ROLES[key][1],
                   "businessId": value} for key, value in bindings.items()],
    }
