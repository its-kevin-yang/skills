from step import read
from layers import parts,draw
from shapely import Polygon,union_all,from_wkb
from pathlib import Path
import argparse,math
from OCP.TopAbs import TopAbs_EDGE
from OCP.GeomAbs import GeomAbs_Circle
from OCP.TopExp import TopExp_Explorer
from OCP.TopAbs import TopAbs_SOLID,TopAbs_FACE,TopAbs_WIRE,TopAbs_REVERSED
from OCP.TopoDS import TopoDS
from OCP.BRepTools import BRepTools_WireExplorer
from OCP.BRepAdaptor import BRepAdaptor_Curve
from OCP.GeomAbs import GeomAbs_Line
from OCP.BRepCheck import BRepCheck_Analyzer
from OCP.Bnd import Bnd_Box
from OCP.BRepBndLib import BRepBndLib
import sys,json
def bounds(a):
 b=Bnd_Box();BRepBndLib.AddOptimal_s(a,b,False,False)
 return b.CornerMin().Coord()+b.CornerMax().Coord()
def explore(a,t):
 it=TopExp_Explorer(a,t)
 while it.More():
  yield it.Current();it.Next()
def facepoly(a,z):
 for f in explore(a,TopAbs_FACE):
  b=bounds(f)
  if abs(b[2]-z)+abs(b[5]-z)>1e-6:continue
  pg=Polygon()
  for wi in explore(f,TopAbs_WIRE):
   it=BRepTools_WireExplorer(TopoDS.Wire(wi));pts=[]
   while it.More():
    e=it.Current();c=BRepAdaptor_Curve(e)
    s,t=c.FirstParameter(),c.LastParameter()
    if e.Orientation()==TopAbs_REVERSED:s,t=t,s
    n=1 if c.GetType()==GeomAbs_Line else max(3,int(abs(t-s)*60))
    pts.extend(c.Value(s+(t-s)*k/n).Coord()[:2] for k in range(n))
    it.Next()
   pg=pg.symmetric_difference(Polygon(pts).buffer(0))
  yield pg
ap=argparse.ArgumentParser()
ap.add_argument('geometry',type=Path);ap.add_argument('step',type=Path);ap.add_argument('out',type=Path)
ap.add_argument('--tol',type=float,default=.003)
ap.add_argument('--names',type=Path,help='JSON mapping of STEP names to FR4, Plated barrels, F pads, B pads')
a=ap.parse_args()
d=json.loads(a.geometry.read_text())
rename={'F ENIG':'F pads','B ENIG':'B pads'}
if a.names:rename.update(json.loads(a.names.read_text()))
h=d['config']['thickness'];t=d['config']['skin']
g={k:from_wkb(v) for k,v in d['layers'].items()}
if not d['config'].get('separate_mask',False):
    t=d['config']['ink']
zmap={'FR4':('board',t),'Plated barrels':('wall',t),'F pads':('F',h),'B pads':('B',0)}
collected={};bad=[];arcs=[];count=0;boxes=[]
linked={};styles=[]
for n,chain,s,_ in read(a.step,styles=styles):
    if chain[0]=='PCB linked models':
        if n in linked:raise ValueError('Duplicate occurrence '+n)
        linked[n]=dict(bounds=bounds(s),colors=sorted({(v[0],round(v[1],4)) for v in styles if v}))
    n=rename.get(n,n)
    boxes.append(bounds(s))
    if not TopExp_Explorer(s,TopAbs_SOLID).More():bad.append(n)
    for solid in explore(s,TopAbs_SOLID):
        count+=1
        if not BRepCheck_Analyzer(solid).IsValid():bad.append(n)
    if n not in zmap:continue
    k,z=zmap[n];collected.setdefault(k,[]).extend(facepoly(s,z))
    if k=='wall':
        for edge in explore(s,TopAbs_EDGE):
            c=BRepAdaptor_Curve(TopoDS.Edge(edge))
            if c.GetType()==GeomAbs_Circle:
                r=c.Circle();arcs.append([*r.Location().Coord()[:2],r.Radius()])
a.out.mkdir(parents=True,exist_ok=True)
errors=[];result=dict(linked=linked,source=a.step.name,solids=count,invalid=bad,errors=errors,tol_mm=a.tol)
if bad or not count:errors.append('invalid solids')
result['bounds_mm']=[(min if i<3 else max)(v) for i,v in enumerate(zip(*boxes))]
for key in ['board','wall','F','B']:
    ref=union_all(parts(g[key],.0000001));got=union_all(collected.get(key,[]))
    if ref.is_empty and got.is_empty:continue
    if got.is_empty or ref.is_empty:errors.append('missing or unexpected '+key);continue
    import shapely as sh
    def directed(a,b):
        points=sh.points(sh.get_coordinates(a.boundary))
        lines=sh.get_parts(b.boundary)
        tree=sh.STRtree(lines)
        return float(sh.distance(points,lines[tree.nearest(points)]).max())
    distance=max(directed(got,ref),directed(ref,got))
    result[key]=dict(regions=len(parts(got,.0001)),expected=len(parts(ref,.0001)),boundary_mm=distance,difference_mm2=got.symmetric_difference(ref).area)
    if distance>a.tol or result[key]['regions']!=result[key]['expected']:errors.append('geometry '+key)
    if key in ('F','B'):
        draw([(g['outline'],'25262C'),(ref,'FF5040'),(got,'0097DB'),(ref&got,'EDC580')],a.out/(key+'_overlay.png'),key=='B')
rows=[]
for p in d['check']:
    if not arcs:errors.append('no circular edges in plated walls');break
    q=min(arcs,key=lambda e:math.dist(e,p));err=math.dist(p[:2],q[:2]);rad=abs(p[2]-q[2])
    rows.append(dict(drill=p,step=q,xy_error=err,r_error=rad))
    if max(err,rad)>a.tol:errors.append('hole '+str(p))
result['holes']=rows
print(count,len(rows),errors,result.get('F'),result.get('B'))
with (a.out/'validation.json').open('x') as f:json.dump(result,f,indent=2,allow_nan=False)
if errors:sys.exit(2)
