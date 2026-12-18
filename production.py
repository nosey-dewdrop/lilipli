"""One millimetre layout shared by SVG, DXF and tiled vector print output."""
import argparse, io, json, math, re, zipfile
from pathlib import Path
from cutting import cut_plan
from shapely import Polygon, Point, constrained_delaunay_triangles
from shapely.affinity import translate
import ezdxf
from reportlab.pdfgen.canvas import Canvas
from reportlab.lib.units import mm

from html import escape
from shapely import LineString
from shapely.affinity import rotate
from shapely.ops import substring

def patterns(doc, *, legacy_tags=False):
    # Recreate archived label geometry only when checking a previous bundle.
    notch,fold_label,seam,dart=('V','KAT','D','P') if legacy_tags else ('v','fold','s','d')
    import workshop as w
    d=doc['design']
    lines,lens,issues=w.validate(d)
    if d.get('draft') or d.get('regions') or d.get('pen') or d.get('trace'):issues.append('finish open drawings.')
    if issues:raise ValueError(' '.join(issues))
    result=[]
    for p in d['panels']:
        pid=p['id']
        line=w.boundary(p)
        margin=p['allowance']
        cut=line.buffer(margin,join_style='mitre')
        if not cut.is_valid or cut.geom_type!='Polygon' or cut.interiors or not cut.buffer(1e-6).covers(line):
            raise ValueError('invalid cut line '+pid)
        # A swallowed inward notch may disappear entirely in a valid GEOS buffer.
        if margin and any(cut.exterior.distance(Point(q))>margin*1.6 for q in line.exterior.coords):
            raise ValueError('allowances overlap at a concave corner. reduce the allowance.')
        fold=p.get('fold')
        if fold:
            edge=lines[pid,fold]
            if len(edge.coords)!=2:raise ValueError('select a straight edge for the fold.')
            a,b=edge.coords
            x,y=[(v-u)/edge.length*60000 for u,v in zip(a,b)]
            for k in (1,-1):
                half=Polygon([(a[0]+x*i-y*j*k,a[1]+y*i+x*j*k) for i,j in [(-1,0),(1,0),(1,1),(-1,1)]])
                if half.buffer(.0001).covers(line):break
            else:raise ValueError('fold line divides the panel.')
            cut=cut.intersection(half)
        marks=[]
        tags=[]
        def mark(edge,t,label):
            pt=lines[pid,edge].interpolate(t,normalized=True)
            marks.append(pt)
            tags.append(label)
        for e in p['edges']:
            for t in e.get('marks',[]):mark(e['id'],t,notch)
            if e['id']==fold:mark(fold,.5,fold_label)
        for i,s in enumerate(d['seams'],1):
            for side in ('a','b'):
                q,e,a,b=s[side]
                if q==pid:
                    for t,text in [(a,'>'),((a+b)/2,'~' if s['ease'] else ''),(b,'|')]:
                        mark(e,t,seam+str(i)+text)
        legs=w.darts(p)
        for i,(a,tip,b) in enumerate(legs,1):
            marks.extend([Point(a),Point(b)])
            tags.extend([dart+str(i)]*2)
        if cut.geom_type!='Polygon':raise ValueError('invalid fold allowance.')
        result.append(dict(id=pid,sew=line,cut=cut,triangles=constrained_delaunay_triangles(line),
            notches=marks,legs=legs,info=dict(name=p['name'],count=p['count'],allowance=margin,grain_deg=p['grain'],
            fold=fold,tags=tags,edges=[dict(id=e['id'],length_mm=lines[pid,e['id']].length,
            points=list(lines[pid,e['id']].coords)) for e in p['edges']])))
    return result,dict(seams=d['seams'],lengths_mm=lens)

def grainline(shape,degrees):
    pt=shape.representative_point()
    ray=rotate(LineString([(pt.x,pt.y-40000),(pt.x,pt.y+40000)]),degrees,pt)
    seg=ray.intersection(shape)
    if seg.geom_type!='LineString':
        seg=next(s for s in seg.geoms if s.distance(pt)<1e-6 and s.geom_type=='LineString')
    return list(substring(seg,.2,.8,normalized=True).coords)

def caption(p):
    if 'name' not in p:return p['id']
    return f"{p['name']} ×{p['count']} / {p['allowance']:g} mm"

def annotate(piece):
    """Deduplicate shared endpoints without removing their identities from the seam map."""
    groups={}
    for (x,y),label in zip(piece['marks'],piece['tags']):
        groups.setdefault((round(x,5),round(y,5)),[]).append(label)
    cut=LineString(piece['cut'])
    left,top,right,bottom=cut.bounds
    labels=[]
    symbols=[]
    for (x,y),tags in groups.items():
        text=' / '.join(dict.fromkeys(tags))
        # Keep grouped tags in the panel's own allocation, away from its neighbours.
        tx=x+3 if x<(left+right)/2 else x-3-1.9*len(text)
        ty=y+6 if y<top+13 else y-3
        labels.append([max(left+1,tx),min(bottom-1,ty),text])
        end=cut.interpolate(cut.project(Point(x,y)))
        distance=math.dist((x,y),(end.x,end.y))
        if distance>.01 and 'KAT' not in tags and 'fold' not in tags:
            k=min(3,distance*.6)/distance
            symbols.append(['notch',end.x,end.y,end.x+(x-end.x)*k,end.y+(y-end.y)*k])
    (x,y),(u,v)=piece['grain']
    norm=math.dist((x,y),(u,v))
    if norm>0:
        k=min(4,norm/4)/norm
        for sign in (-1,1):
            symbols.append(['arrow',u,v,u+k*(x-u+sign*(y-v)/2),v+k*(y-v-sign*(x-u)/2)])
    piece.update(labels=labels,symbols=symbols)

def layout(doc, allowance=10, width=1500, centre=False, *, legacy_tags=False):
    studio=doc.get('schema')==2
    if studio:
        shapes,template=patterns(doc,legacy_tags=legacy_tags)
        if not 400<=width<=3000:raise ValueError('invalid width.')
    elif doc['unit']!='m' or not 1<=allowance<=30 or not 400<=width<=3000:
        raise ValueError('check units, allowance and roll width')
    if not studio:
        shapes=[]
        template=cut_plan(doc,centre)
    for panel in template.get('panels',[]):
        pid=panel['id']
        if not re.fullmatch('[a-zA-Z0-9_-]+',pid) or any(p['id']==pid for p in shapes):
            raise ValueError('invalid or duplicate panel')
        line=Polygon([(x*1000,y*1000) for x,y in panel['points']])
        if not line.is_valid or line.area<=0:
            raise ValueError('invalid contour '+pid)
        cut=line.buffer(allowance,join_style='mitre')
        if cut.geom_type!='Polygon' or cut.interiors or not cut.covers(line):
            raise ValueError('invalid offset '+pid)
        triangles=constrained_delaunay_triangles(line)
        if abs(triangles.area-line.area)>1e-5 or not line.covers(triangles):
            raise ValueError('invalid panel triangulation')
        notches=[]
        for m in template.get('notches',[]):
            if m['edge'].split('.')[0]==pid:
                point=Point(*(c*1000 for c in m['point_m']))
                if line.boundary.distance(point)>0.01:
                    raise ValueError('detached notch')
                notches.append(point)
        shapes.append(dict(id=pid,sew=line,cut=cut,triangles=triangles,notches=notches))
    # Keep grain vertical. Search non-overlapping rows without rotating pieces.
    rows=[]
    pieces=[]
    for p in sorted(shapes,key=lambda p:-p['cut'].bounds[3]+p['cut'].bounds[1]):
        left,top,right,bottom=p['cut'].bounds
        w,h=right-left,bottom-top
        if w>width:
            raise ValueError('roll too narrow for '+p['id'])
        row=next((r for r in rows if r[0]+w<=width and h<=r[2]),None)
        if row is None:
            row=[0,sum(r[2]+5 for r in rows),h]
            rows.append(row)
        dx,dy=row[0]-left,row[1]-top
        row[0]+=w+5
        def moved(shape):
            return translate(shape,dx,dy)
        cut=moved(p['cut'])
        sew=moved(p['sew'])
        if any(cut.intersects(Polygon(q['cut'])) for q in pieces):
            raise ValueError('overlapping pieces')
        cx,cy=sew.centroid.coords[0]
        g=(sew.bounds[3]-sew.bounds[1])*0.22
        pieces.append(dict(id=p['id'],cut=list(cut.exterior.coords),sew=list(sew.exterior.coords),
            grain=[(cx,cy-g),(cx,cy+g)],marks=[moved(m).coords[0] for m in p['notches']],
            area_mm2=sew.area,triangles=len(p['triangles'].geoms),offset_mm=[dx,dy]))
        if studio:
            pieces[-1].update(p['info'])
            if p['legs']:pieces[-1]['darts']=[list(moved(LineString(t)).coords) for t in p['legs']]
            pieces[-1]['grain']=grainline(sew,p['info']['grain_deg'])
            annotate(pieces[-1])
    if not pieces:
        raise ValueError('no pieces')
    return dict(unit='mm',version=doc.get('version'),checksum=doc.get('checksum'),
        centre=centre,joins=template.get('joins',[]),cut_chains=template.get('chains',[]),
        spec=dict(lengths_mm=template['lengths_mm']) if studio else doc['spec'],seams=template['seams'],allowance=None if studio else allowance,roll_width=width,
        width=max(r[0]-5 for r in rows),height=rows[-1][1]+rows[-1][2],pieces=pieces)

def svg(plan):
    w,h=plan['width']+20,plan['height']+20
    if plan['allowance'] is None:w=max(130,w)
    lines=[f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}mm" height="{h}mm" viewBox="-10 -10 {w} {h}" fill="none" stroke-width=".5">']
    if plan['allowance'] is None:
        lines.append(f'<path stroke="black" d="M0 -7v4m0 -2h100m0 -2v4"/><text x="102" y="-3" fill="black" font-size="4">100 mm · v{plan["version"]}</text>')
    for p in plan['pieces']:
        lines.append(f'<g id="{p["id"]}">')
        for layer,color in [('cut','#182b30'),('sew','#147969'),('grain','#666')]:
            coords=' '.join(f'{x:.4f},{y:.4f}' for x,y in p[layer])
            lines.append(f'<polyline data-role="{layer}" stroke="{color}" points="{coords}"/>')
        for leg in p.get('darts',[]):
            coords=' '.join(f'{x:.4f},{y:.4f}' for x,y in leg)
            lines.append(f'<polyline data-role="dart" stroke="#984b28" stroke-dasharray="2 1" points="{coords}"/>')
        for x,y in p['marks']:
            lines.append(f'<circle cx="{x}" cy="{y}" r="1.5" stroke="black"/>')
        for kind,x,y,u,v in p.get('symbols',[]):
            lines.append(f'<line data-role="{kind}" x1="{x}" y1="{y}" x2="{u}" y2="{v}" stroke="#342e29"/>')
        for x,y,tag in p.get('labels',[]):
            lines.append(f'<text x="{x}" y="{y}" fill="#542" font-size="3">{escape(tag)}</text>')
        x,y=p['grain'][0]
        lines.append(f'<text x="{x+4}" y="{y+5}" font-size="5" fill="#222">{escape(caption(p))}</text></g>')
    return '\n'.join(lines+['</svg>'])

def dxf(plan):
    doc=ezdxf.new('R2010',units=ezdxf.units.MM)
    m=doc.modelspace()
    for p in plan['pieces']:
        for key in ['cut','sew','grain','marks']:
            name=p['id']+'_'+key
            doc.layers.add(name)
            att={'layer':name}
            if key=='marks':
                for x,y in p[key]:
                    m.add_circle((x,-y),1.5,dxfattribs=att)
            else:
                pts=p[key] if key=='grain' else p[key][:-1]
                m.add_lwpolyline([(x,-y) for x,y in pts],close=key!='grain',dxfattribs=att)
        if p.get('darts'):
            name=p['id']+'_dart'
            doc.layers.add(name)
            for leg in p['darts']:m.add_lwpolyline([(x,-y) for x,y in leg],dxfattribs={'layer':name})
        if 'tags' in p:
            for kind,x,y,u,v in p['symbols']:
                layer=p['id']+('_marks' if kind=='notch' else '_grain')
                m.add_line((x,-y),(u,-v),dxfattribs={'layer':layer})
            for x,y,tag in p['labels']:
                m.add_text(tag,height=3).set_placement((x,-y))
            x,y=p['grain'][0]
            m.add_text(caption(p),height=4).set_placement((x+3,-y))
    if plan['allowance'] is None:
        m.add_line((0,6),(100,6))
        m.add_text('100 mm / v'+str(plan['version']),height=3).set_placement((105,6))
    buf=io.StringIO()
    doc.write(buf)
    return buf.getvalue()

def pdf(plan,paper):
    out=io.BytesIO()
    w,h={'A4':(210,297),'A0':(841,1189)}[paper]
    tw,th=w-24,h-36
    overlap=10
    cols=max(1,math.ceil((plan['width']-overlap)/(tw-overlap)))
    rows=max(1,math.ceil((plan['height']-overlap)/(th-overlap)))
    canvas=Canvas(out,pagesize=(w*mm,h*mm),invariant=True)
    for row in range(rows):
        for col in range(cols):
            x0,y0=col*(tw-overlap),row*(th-overlap)
            canvas.saveState()
            canvas.scale(mm,mm)
            canvas.setFont('Helvetica',3)
            canvas.drawString(12,h-11,f"lilipli v{plan['version']}  |  {paper.lower()}  {row+1}/{rows} - {col+1}/{cols}  |  100%  |  overlap 10 mm")
            canvas.setLineWidth(.25)
            canvas.line(12,10,112,10)
            for x in [12,112]:canvas.line(x,8,x,12)
            canvas.drawString(116,9,'100 mm')
            canvas.translate(12,h-18)
            canvas.scale(1,-1)
            canvas.rect(0,0,tw,th)
            for x in [5,tw-5]:
                for y in [5,th-5]:
                    canvas.line(x-3,y,x+3,y)
                    canvas.line(x,y-3,x,y+3)
            bounds=canvas.beginPath()
            bounds.rect(0,0,tw,th)
            canvas.clipPath(bounds,stroke=0)
            canvas.translate(-x0,-y0)
            for p in plan['pieces']:
                for key in ['cut','sew','grain']:
                    path=canvas.beginPath()
                    path.moveTo(*p[key][0])
                    for point in p[key][1:]:path.lineTo(*point)
                    canvas.setDash([3,2] if key=='sew' else [])
                    canvas.drawPath(path)
                for (x,y),(u,v),(a,b) in p.get('darts',[]):
                    canvas.setDash([2,1])
                    canvas.line(x,y,u,v)
                    canvas.line(u,v,a,b)
                    canvas.setDash([])
                for x,y in p['marks']:canvas.circle(x,y,1.5)
                for _,x,y,u,v in p.get('symbols',[]):canvas.line(x,y,u,v)
                canvas.saveState()
                canvas.scale(1,-1)
                x,y=p['grain'][0]
                canvas.drawString(x+4,-y-5,caption(p).translate(str.maketrans('İıŞşĞğ','IiSsGg')))
                for mx,my,tag in p.get('labels',[]):
                    canvas.drawString(mx,-my,tag)
                canvas.restoreState()
            canvas.restoreState()
            canvas.showPage()
    canvas.save()
    return out.getvalue(),[rows,cols]

def package(doc,allowance=10,width=1500,centre=False):
    plan=layout(doc,allowance,width,centre)
    buf=io.BytesIO()
    plan['tiles']={}
    with zipfile.ZipFile(buf,'w',zipfile.ZIP_DEFLATED) as z:
        for paper in ['A4','A0']:
            data,plan['tiles'][paper]=pdf(plan,paper)
            z.writestr(paper+'.pdf',data)
        z.writestr('pieces.svg',svg(plan))
        z.writestr('pieces.dxf',dxf(plan))
        z.writestr('layout.json',json.dumps(plan,allow_nan=False,indent=2))
    return buf.getvalue()

def measure(blob,doc):
    """Read only our own bundle. Never extract or render uploaded markup."""
    import xml.etree.ElementTree as ET
    plan=layout(doc)
    try:
        with zipfile.ZipFile(io.BytesIO(blob)) as z:
            names=['layout.json','pieces.svg','pieces.dxf','A0.pdf','A4.pdf']
            if sorted(z.namelist())!=sorted(names) or sum(i.file_size for i in z.infolist())>32_000_000:
                raise ValueError('unexpected package contents.')
            meta=json.loads(z.read('layout.json'))
            if doc.get('sourceVersion') and meta.get('checksum')==doc.get('source'):
                doc=dict(doc,checksum=doc['source'],version=doc['sourceVersion'])
                plan=layout(doc)
            if meta.get('checksum')!=doc['checksum'] or meta.get('version')!=doc['version']:
                raise ValueError('package does not belong to selected version.')
            meta.pop('tiles',None)
            if meta!=json.loads(json.dumps(plan)):
                plan=layout(doc,legacy_tags=True)
                if meta!=json.loads(json.dumps(plan)):
                    raise ValueError('pattern does not match version.')
            data=z.read('pieces.svg')
            if data!=svg(plan).encode():raise ValueError('svg outline changed.')
            root=ET.fromstring(data)
    except (zipfile.BadZipFile,KeyError,AttributeError,RuntimeError,UnicodeError) as err:
        raise ValueError('could not read pattern package.') from err
    for p in plan['pieces']:
        group=root.find("./{*}g[@id='"+p['id']+"']")
        row=group.find("./{*}polyline[@data-role='sew']")
        pts=[tuple(map(float,q.split(','))) for q in row.attrib['points'].split()]
        start=0
        for e in p['edges']:
            stop=start+len(e['points'])
            e['measured']=pts[start:stop]
            e['mm']=LineString(e['measured']).length
            start=stop-1
        if start+1!=len(pts):raise ValueError('missing svg seam line.')
    return plan

if __name__=='__main__':
    arg=argparse.ArgumentParser()
    arg.add_argument('source',type=Path)
    arg.add_argument('output',type=Path)
    arg.add_argument('--allowance',type=int,default=10)
    arg.add_argument('--width',type=int,default=1500)
    arg.add_argument('--centre',action='store_true')
    args=arg.parse_args()
    packet=json.loads(args.source.read_bytes())
    if packet.get('format')=='lilipli-workshop-2':
        from design import unpack
        packet=dict(schema=2,design=unpack(packet),version=packet['version'],checksum=packet['source'])
    elif 'checksum' in packet:
        from app import checksum
        content=dict(packet)
        tag=content.pop('checksum')
        if tag!=checksum(content):raise ValueError('revision checksum mismatch')
    blob=package(packet,args.allowance,args.width,args.centre)
    with args.output.open('xb') as f:f.write(blob)
