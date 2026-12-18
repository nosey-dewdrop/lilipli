"""A-line manufacturing variants. Coordinates stay in the source panel frame (m)."""
import math
from shapely import Polygon, LineString, Point
from shapely.ops import split, unary_union


def check_template(doc):
    """Check the assembly against the actual cut geometry, not the cached lengths."""
    template = doc['template']
    spec = doc['spec']
    if spec['length_cm'] != doc['cm'] or doc['unit'] != 'm':
        raise ValueError('measurement or unit mismatch.')
    panels = {p['id']: p['points'] for p in template['panels']}
    if len(template['panels']) != 4 or set(panels) != {'front','back','band-front','band-back'}:
        raise ValueError('missing or duplicate panels.')
    edges = {}
    for side in ('front','back'):
        p = panels[side]
        belt = panels['band-'+side]
        n = len(p)//2
        if n < 3 or len(p) != 2*n or len(belt) != 4:
            raise ValueError('panel structure mismatch.')
        edges.update({
            side+'.waist': p[:n], side+'.left': [p[-1],p[0]], side+'.right': p[n-1:n+1],
            'band-'+side+'.bottom': belt[2:], 'band-'+side+'.right': belt[1:3],
            'band-'+side+'.left': [belt[-1],belt[0]]
        })
        for i in range(n):
            if abs(math.dist(p[i],p[-1-i])-doc['cm']/100) > 1e-7:
                raise ValueError('length does not match the pattern.')
        if abs(math.dist(*belt[2:])*2-spec['waist_m']) > 1e-7:
            raise ValueError('waistband measurement mismatch.')
    seams = template['seams']
    if len(seams) != 6 or len(template['lengths_m']) != 6:
        raise ValueError('seam count mismatch.')
    for (a,b), recorded in zip(seams,template['lengths_m']):
        if a not in edges or b not in edges or a == b:
            raise ValueError('missing or duplicate seam endpoint.')
        if a.endswith('.bottom'):
            valid = b == a[5:-7]+'.waist'
        else:
            valid = a in ('front.right','front.left','band-front.right','band-front.left') and b == (
                a.split('.')[0].replace('front','back') + ('.left' if a.endswith('.right') else '.right'))
        if not valid:
            raise ValueError('wrong seam direction or panel.')
        actual = [LineString(edges.pop(k)).length for k in (a,b)]
        if abs(actual[0]-actual[1]) > .0001 or math.dist(actual,recorded) > 1e-7:
            raise ValueError('seam length mismatch.')


def cut_plan(doc, centre=False):
    check_template(doc)
    source = doc['template']
    if any(line.get('cut') for line in doc.get('lines',[])):
        if centre:raise ValueError('stroke cuts and center seams cannot be combined.')
        return from_strokes(doc)
    if not centre:
        return source
    panels, marks, joins = [], [], []
    for panel in source['panels']:
        pid = panel['id']
        notches = [m for m in source['notches'] if m['edge'].split('.')[0] == pid]
        if pid.startswith('band-'):
            panels.append(panel)
            marks.extend(notches)
            continue
        shape = Polygon(panel['points'])
        if not shape.is_valid:
            raise ValueError('invalid cutting line.')
        halves = sorted(split(shape,LineString([(0,-1),(0,2)])).geoms,key=lambda p:p.centroid.x)
        if len(halves)!=2 or not unary_union(halves).equals(shape):
            raise ValueError('center seam panels do not reconstruct the original pattern.')
        shared = halves[0].boundary.intersection(halves[1].boundary)
        if shared.geom_type!='LineString' or abs(shared.length-doc['cm']/100)>1e-7:
            raise ValueError('incorrect center seam length.')
        joins.append(dict(pair=[pid+'-L.centre',pid+'-R.centre'],reverse=True,
                          length_m=shared.length,line_m=list(shared.coords)))
        for suffix,half in zip(('-L','-R'),halves):
            key = pid+suffix
            panels.append(dict(id=key,points=list(half.exterior.coords)[:-1]))
            for mark in notches:
                if half.boundary.distance(Point(mark['point_m'])) < 1e-8:
                    marks.append(dict(mark,edge=key+'.'+mark['edge'].split('.')[1]))
    def chain(edge):
        panel,name = edge.split('.')
        if panel.startswith('band-'):
            return [edge]
        sides = {'left':['L'],'right':['R'],'waist':['L','R']}[name]
        return [panel+'-'+s+'.'+name for s in sides]
    chains = [[chain(a),chain(b)] for a,b in source['seams']]
    chains.extend([[[a],[b]] for a,b in (j['pair'] for j in joins)])
    return dict(panels=panels,notches=marks,seams=source['seams'],chains=chains,joins=joins)


def from_strokes(doc):
    from panels import cuts
    split_by=cuts(doc)
    source=doc['template']
    panels,marks=[],[]
    for p in source['panels']:
        pid=p['id']
        children=split_by[pid]['panels'] if pid in split_by else [p]
        panels.extend(children)
        for m in source['notches']:
            edge=m['edge'].split('.')
            if edge[0]!=pid:continue
            for child in children:
                if Polygon(child['points']).boundary.distance(Point(m['point_m']))<1e-8:
                    marks.append(dict(m,edge=child['id']+'.'+edge[1]))
    def chain(edge):
        pid,side=edge.split('.')
        if pid not in split_by:return [edge]
        names=[pid+'-upper',pid+'-lower']
        if side=='waist':names=names[:1]
        elif side=='left':names.reverse()
        return [name+'.'+side for name in names]
    pairs=[[chain(a),chain(b)] for a,b in source['seams']]
    joins=[entry['join'] for entry in split_by.values()]
    pairs.extend([[[a],[b]] for a,b in (j['pair'] for j in joins)])
    return dict(panels=panels,notches=marks,seams=source['seams'],chains=pairs,joins=joins)
