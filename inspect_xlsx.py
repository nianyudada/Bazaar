import sys, zipfile, xml.etree.ElementTree as ET
from pathlib import Path

def read_book(path):
    ns={'m':'http://schemas.openxmlformats.org/spreadsheetml/2006/main','r':'http://schemas.openxmlformats.org/officeDocument/2006/relationships'}
    with zipfile.ZipFile(path) as z:
        strings=[]
        if 'xl/sharedStrings.xml' in z.namelist():
            root=ET.fromstring(z.read('xl/sharedStrings.xml'))
            strings=[''.join(t.text or '' for t in si.findall('.//m:t',ns)) for si in root.findall('m:si',ns)]
        wb=ET.fromstring(z.read('xl/workbook.xml'))
        rel=ET.fromstring(z.read('xl/_rels/workbook.xml.rels'))
        targets={r.attrib['Id']:r.attrib['Target'] for r in rel}
        sheets=[]
        for s in wb.findall('m:sheets/m:sheet',ns):
            target=targets[s.attrib['{'+ns['r']+'}id']]
            path2=target.lstrip('/') if target.startswith('/') else 'xl/'+target
            root=ET.fromstring(z.read(path2))
            rows=[]
            for row in root.findall('.//m:sheetData/m:row',ns):
                cells={}
                for c in row.findall('m:c',ns):
                    v=c.find('m:v',ns)
                    val=v.text if v is not None else ''
                    if c.get('t')=='s' and val: val=strings[int(val)]
                    elif c.get('t')=='inlineStr': val=''.join(t.text or '' for t in c.findall('.//m:t',ns))
                    if val!='': cells[c.get('r','')]=val
                if cells: rows.append(cells)
            sheets.append((s.get('name'),rows))
        return sheets

if __name__=='__main__':
    for name,rows in read_book(sys.argv[1]):
        print(name,len(rows))
        for r in rows[:12]: print(r)
