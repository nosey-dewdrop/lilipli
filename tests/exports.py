"""Round-trip the actual Rust output through independent format readers."""
from pathlib import Path
import io, json, math, sys, subprocess, zipfile, xml.etree.ElementTree as ET
import ezdxf
from pypdf import PdfReader
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from production import layout, package

def check(blob,d):
    with zipfile.ZipFile(io.BytesIO(blob)) as z:
        plan=json.loads(z.read('layout.json'))
        assert plan['spec']==d['spec'] and plan['seams']==d['template']['seams']
        assert plan['checksum']==d.get('checksum') and plan['version']==d.get('version')
        ids={p['id'] for p in d['template']['panels']}
        svg=ET.fromstring(z.read('pieces.svg'))
        assert {g.attrib['id'] for g in svg}==ids
        assert svg.attrib['width'].endswith('mm')
        assert len(svg.findall('.//{*}circle'))==8
        doc=ezdxf.read(io.StringIO(z.read('pieces.dxf').decode()))
        assert doc.units==ezdxf.units.MM
        entities={e.dxf.layer:e for e in doc.modelspace().query('LWPOLYLINE')}
        assert len(entities)==12
        for p in plan['pieces']:
            pid=p['id']
            assert p['triangles']>=2 and p['area_mm2']>0
            raw=next(q['points'] for q in d['template']['panels'] if q['id']==pid)
            restored=entities[pid+'_sew'].get_points('xy')
            assert len(raw)==len(restored)
            for (x,y),(a,b) in zip(raw,restored):
                assert math.dist((1000*x,1000*y),(a-p['offset_mm'][0],-b-p['offset_mm'][1]))<1e-5
            if pid.startswith('band-'):
                xs=[v[0] for v in entities[pid+'_cut'].get_points('xy')]
                assert abs(max(xs)-min(xs)-500*d['spec']['waist_m']-2*plan['allowance'])<1e-5
        for paper,w,h in [('A4',210,297),('A0',841,1189)]:
            pages=PdfReader(io.BytesIO(z.read(paper+'.pdf'))).pages
            r,c=plan['tiles'][paper]
            assert len(pages)==r*c
            assert c*(w-24)-(c-1)*10>=plan['width'] and r*(h-36)-(r-1)*10>=plan['height']
            for page in pages:
                assert abs(float(page.mediabox.width)*25.4/72-w)<0.001
                assert abs(float(page.mediabox.height)*25.4/72-h)<0.001
                assert '100 mm' in page.extract_text()
                content=page.get_contents().get_data()
                assert b'12 10 m 112 10 l' in content and b'2.834646' in content
        print(d['cm'],plan['tiles'],plan['height'],[q['triangles'] for q in plan['pieces']])

if __name__=='__main__':
    for cm in [47,69]:
        d=json.loads(subprocess.check_output([ROOT/'target/release/lilipli',str(cm),'80','firm']))
        check(package(d,12,1450),d)
    for bad in [dict(width=400),dict(allowance=-1)]:
        try:layout(d,**bad)
        except ValueError:pass
        else:raise AssertionError(bad)
    d['template']['panels'][0]['points']=[[0,0],[1,1],[0,1],[1,0]]
    try:layout(d)
    except ValueError:pass
    else:raise AssertionError('self-crossing panel accepted')
