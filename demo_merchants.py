"""Local-only sample merchant profiles."""
import json
import re

PROFILES = [
    ("青禾果蔬有限公司", "果蔬生鲜", ["橘子", "苹果", "青菜"]),
    ("鲜源禽蛋有限公司", "禽蛋生鲜", ["鸡蛋", "鹌鹑蛋"]),
    ("麦香烘焙有限公司", "餐饮美食", ["吐司", "面包", "蛋糕"]),
    ("邻里粮油有限公司", "粮油食品", ["大米", "食用油", "杂粮"]),
    ("花田花艺有限公司", "花艺绿植", ["鲜花", "绿植", "多肉"]),
    ("悦读文化有限公司", "文化阅读", ["图书", "文具"]),
    ("和美豆制品有限公司", "食品生鲜", ["豆腐", "豆浆", "豆干"]),
    ("四季茶饮有限公司", "餐饮美食", ["茶叶", "咖啡", "饮品"]),
    ("小满水产有限公司", "水产生鲜", ["鲜鱼", "虾", "贝类"]),
    ("乐邻日用品有限公司", "生活服务", ["纸巾", "洗衣液", "肥皂"]),
]


def product_tags(value):
    """Accept a list or a comma-separated form value and store unique tags."""
    if isinstance(value, str):
        value = re.split(r"[,，、\n]+", value)
    if not isinstance(value, list):
        raise ValueError("商品标签格式无效")
    tags = list(dict.fromkeys(str(item).strip() for item in value if str(item).strip()))
    if len(tags) > 20 or any(len(tag) > 30 for tag in tags):
        raise ValueError("商品标签最多 20 个，每个不超过 30 字")
    return tags


def encode_products(value):
    return json.dumps(product_tags(value), ensure_ascii=False)
