"""Convert the supplied community workbook into a local initialization dataset."""
import json
from decimal import Decimal
import re
import sys
import zipfile
import xml.etree.ElementTree as ET
from pathlib import Path
from inspect_xlsx import read_book

def convert(path):
    sheets=read_book(path)
    name,rows=sheets[0]
    headers={re.sub(r'\d+','',k):v for k,v in rows[1].items()}
    cells={k:v for row in rows[2:] for k,v in row.items()}
    with zipfile.ZipFile(path) as z:
        root=ET.fromstring(z.read('xl/worksheets/sheet1.xml'))
    for e in root.iter():
        if not e.tag.endswith('}mergeCell'): continue
        m=re.fullmatch(r'([B-EQ])(\d+):\1(\d+)',e.get('ref',''))
        if not m: continue
        col,first,last=m.groups()
        value=cells.get(col+first,'')
        for n in range(int(first)+1,int(last)+1):
            cells.setdefault(col+str(n),value)
    if len(headers)!=18 or headers.get('R')!='小区地址（核实补全）':
        raise ValueError("请使用包含全部 18 列的社区清单")
    formulas=[]
    for cell in root.findall('.//{*}c'):
        f=cell.find('{*}f')
        if f is None: continue
        ref=cell.get('r')
        n=ref[1:]
        if ref!='N'+n or f.text!=f'L{n}*M{n}':
            raise ValueError(f"未识别的公式 {ref}")
        formulas.append(int(n))
        cells[ref]=str((Decimal(cells.get('L'+n) or 0)*Decimal(cells.get('M'+n) or 0)).normalize().__format__('f'))
    areas={}
    records=[]
    for n in range(3, max(int(re.search(r'\d+',k).group()) for k in cells)+1):
        raw={headers.get(col,col):cells[col+str(n)] for col in headers if cells.get(col+str(n),'')!=''}
        if not raw: continue
        district=cells.get('B'+str(n),'')
        street=cells.get('C'+str(n),'')
        committee=cells.get('D'+str(n),'')
        key=(district,street,committee)
        if district and committee:
            street=street or '未注明街道'
            key=(district,street,committee)
            if key not in areas:
                areas[key]={'district':district,'street':street,'community':committee,'address':cells.get('E'+str(n),'')}
            area_index=list(areas).index(key)+1
        else: area_index=None
        records.append({'source_row':n,'area_index':area_index,'values':raw})
    return {'columns':list(headers.values()),'formulas':formulas,'source':Path(path).name,'sheet':name,'areas':list(areas.values()),'records':records}

if __name__=='__main__':
    data=convert(sys.argv[1])
    out=Path(__file__).with_name('community_seed.json')
    out.write_text(json.dumps(data,ensure_ascii=False,indent=2),encoding='utf-8')
    print(f"区域 {len(data['areas'])}，源数据行 {len(data['records'])}，未关联 {sum(r['area_index'] is None for r in data['records'])}")
