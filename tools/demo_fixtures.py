"""Fictional, shareable fixtures for a fresh local demo."""

COLUMNS = ["序号", "区", "街道", "居委会", "居委会地址", "居委会下辖小区", "活动已举办过",
           "已联系未举办", "待联系", "直接关系", "第三方合作", "社区总户数", "倍数",
           "社区总人数", "社区老年人   总数", "贫困户数", "备注", "小区地址（核实补全）"]


def community_seed():
    records = []
    for i, name in enumerate(("演示花园一苑", "演示花园二苑", "演示花园三苑"), 1):
        values = dict.fromkeys(COLUMNS, "")
        values.update({"序号": str(i), "区": "演示区", "街道": "演示街道", "居委会": "演示社区",
                       "居委会下辖小区": name, "社区总户数": "20", "倍数": "2"})
        records.append({"source_row": i + 2, "values": values})
    return {"columns": COLUMNS, "source": "虚构演示清单", "formulas": [3, 4, 5], "records": records}
