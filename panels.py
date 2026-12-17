"""Split a panel using a transverse material-space stroke. No garment-specific IDs."""
from bisect import bisect_right
from math import dist,isfinite
from shapely import Polygon,LineString,Point
from shapely.ops import split,unary_union


def divide(panel,path):
    """Coordinates in metres. Extend both ends slightly across the boundary."""
    shape=Polygon(panel['points'])
    if not shape.is_valid or shape.area<1e-8 or len(path)<2:
        raise ValueError('Geçersiz parça veya çizgi.')
    def extend(a,b):
        d=dist(a,b)
        if d<1e-9 or shape.boundary.distance(Point(a))>1e-7:
            raise ValueError('Kesim parça sınırında bitmeli.')
        return [x+1e-5*(x-y)/d for x,y in zip(a,b)]
    line=LineString([extend(path[0],path[1]),*path[1:-1],extend(path[-1],path[-2])])
    if not line.is_simple:
        raise ValueError('Çizgi kendi üzerinden geçiyor.')
    parts=sorted(split(shape,line).geoms,key=lambda q:q.centroid.y)
    if (len(parts)!=2 or min(p.area for p in parts)<shape.area*.01
            or unary_union(parts).symmetric_difference(shape).area>1e-10):
        raise ValueError('Kesim iki kullanılabilir parça oluşturmadı.')
    common=parts[0].boundary.intersection(parts[1].boundary)
    if abs(common.length-LineString(path).length)>1e-7:
        raise ValueError('Dikiş sınırla uyuşmuyor.')
    name=panel['id']
    children=[dict(id=name+suffix,points=[list(xy) for xy in p.exterior.coords[:-1]])
              for p,suffix in zip(parts,('-upper','-lower'))]
    return dict(parent=name,panels=children,join=dict(
        pair=[child['id']+'.cut' for child in children],reverse=True,
        length_m=common.length,line_m=path))


def transverse(panel,grid,points):
    """Grid rows follow drop, columns run left to right. Extend at constant drop."""
    if len(points)<2 or len(grid)<2 or len(grid[0])<2:
        raise ValueError('Yatay bir çizgi çizin.')
    cols=len(grid[0])-1
    if any(len(row)!=cols+1 for row in grid):
        raise ValueError('Izgara boyutu tutarsız.')
    anchors=[]
    for u,v,*_ in points:
        if not (isfinite(u) and isfinite(v) and 0<=u<=1 and .05<=v<=.95):
            raise ValueError('Bel ve etek ucundan uzak bir hat çizin.')
        if not anchors or (u,v)!=anchors[-1]:anchors.append((u,v))
    if anchors[0][0]>anchors[-1][0]:anchors.reverse()
    if anchors[-1][0]-anchors[0][0]<.15 or any(a[0]>=b[0] for a,b in zip(anchors,anchors[1:])):
        raise ValueError('Geri dönmeden genişliğin en az %15’i boyunca yatay çizin.')
    us=[a[0] for a in anchors]
    uv=[]
    path=[]
    for i in range(cols+1):
        u=i/cols
        j=bisect_right(us,u)
        if j==0:v=anchors[0][1]
        elif j==len(us):v=anchors[-1][1]
        else:
            (a,b),(c,d)=anchors[j-1:j+1]
            v=b+(u-a)*(d-b)/(c-a)
        y=v*(len(grid)-1)
        r=int(y)
        path.append([a+(b-a)*(y-r) for a,b in zip(grid[r][i],grid[r+1][i])])
        uv.append([u,v,1])
    return dict(divide(panel,path),uv=uv)


def cuts(doc):
    mesh=doc['cloth']
    pieces={p['id']:p for p in doc['template']['panels']}
    result={}
    for line in doc.get('lines',[]):
        if not line.get('cut'):continue
        name=line['panel']
        if name in result:raise ValueError('Parça başına bir kesim destekleniyor.')
        a,b=mesh['panels'][name]
        n=b-a+1
        grid=[mesh['local_m'][i:i+n] for i in range(0,len(mesh['local_m']),n)]
        result[name]=transverse(pieces[name],grid,line['points'])
    return result
