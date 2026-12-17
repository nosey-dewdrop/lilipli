"""A transverse stroke on two skirt panels and a separate apron bib."""
import copy,json,sys,subprocess
from pathlib import Path
from shapely import Polygon
from shapely.ops import unary_union
root=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(root))
from panels import transverse,cuts
from production import layout

def check(parent,cut):
    a,b=[Polygon(q['points']) for q in cut['panels']]
    assert a.is_valid and b.is_valid and a.intersection(b).area<1e-10
    assert unary_union([a,b]).symmetric_difference(Polygon(parent['points'])).area<1e-10
    assert abs(a.boundary.intersection(b.boundary).length-cut['join']['length_m'])<1e-8
    print(parent['id'],cut['join']['length_m'])

d=json.loads(subprocess.check_output([root/'target/release/lilipli','54','78','soft']))
points=json.loads((root/'examples/stripe.json').read_bytes())['recipe']['lines'][0]['points']
d['lines']=[dict(panel=p,points=points,cut=True) for p in ['front','back']]
for panel in d['template']['panels'][2:]:
    check(panel,cuts(d)[panel['id']])
plan=layout(d)
assert len(plan['pieces'])==6 and len(plan['cut_chains'])==8
# Standalone trapezoidal bib, 22 cm at the chest, 36 cm at the waist.
grid=[[[(i/24-.5)*w,y] for i in range(25)] for w,y in [(.22,0),(.36,.29)]]
bib=dict(id='apron-bib',points=[grid[0][0],grid[0][-1],grid[1][-1],grid[1][0]])
cut=transverse(bib,grid,points)
check(bib,cut)
assert cut['join']['pair']==['apron-bib-upper.cut','apron-bib-lower.cut']
assert transverse(bib,grid,list(reversed(points)))==cut
for bad in [points[:1],[[.4,.2],[.6,.4],[.3,.5],[.9,.7]],[[.1,0],[.9,.4]]]:
    try:transverse(bib,grid,bad)
    except ValueError:pass
    else:raise AssertionError(bad)
