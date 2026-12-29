from layers import parts
import math, json, argparse
from pathlib import Path
from shapely import from_wkb,box,Point,Polygon,union_all
from shapely.affinity import rotate,translate
from OCP.gp import gp_Trsf,gp_Ax1,gp_Dir,gp_Quaternion,gp_EulerSequence
from OCP.BRepBuilderAPI import BRepBuilderAPI_Transform
from step import read,bounds
from OCP.STEPControl import STEPControl_Controller
from OCP.Interface import Interface_Static
from OCP.gp import gp_Pnt,gp_Vec
from OCP.BRepBuilderAPI import BRepBuilderAPI_MakeEdge as Edge,BRepBuilderAPI_MakeWire as Wire,BRepBuilderAPI_MakeFace as Face
from OCP.GC import GC_MakeArcOfCircle
from OCP.BRepPrimAPI import BRepPrimAPI_MakePrism
from OCP.BRep import BRep_Builder
from OCP.TopoDS import TopoDS_Compound
from OCP.BRepCheck import BRepCheck_Analyzer
from OCP.XCAFDoc import XCAFDoc_DocumentTool as DT,XCAFDoc_ColorType as CT
from OCP.TDocStd import TDocStd_Document
from OCP.TCollection import TCollection_ExtendedString as ES
from OCP.TDataStd import TDataStd_Name
from OCP.Quantity import Quantity_ColorRGBA,Quantity_Color,Quantity_TOC_sRGB
from OCP.STEPCAFControl import STEPCAFControl_Writer
from OCP.IFSelect import IFSelect_RetDone
from shapely import orient_polygons
from collections import defaultdict
import sys, re, subprocess, tempfile

from linked import Instances, models
from project import publish, OUTPUT, initialize
instances=Instances()
groups=defaultdict(list);opacity={}
def wire(l,z,arcs):
 pts=list(l.coords);ww=Wire();i=0
 def pt(j):return gp_Pnt(*pts[j],z)
 while i<len(pts)-1:
  j=i+1;e=None
  if arcs and i+4<len(pts):
   ax,ay=pts[i];bx,by=pts[i+2];cx,cy=pts[i+4]
   bx-=ax;by-=ay;cx-=ax;cy-=ay;det=2*(bx*cy-by*cx)
   if abs(det)>1e-10:
    u=(cy*(bx*bx+by*by)-by*(cx*cx+cy*cy))/det;v=(bx*(cx*cx+cy*cy)-cx*(bx*bx+by*by))/det
    rad=math.hypot(u,v);q=i
    if rad<4:
     for k in range(i+1,len(pts)):
      x,y=pts[k];xp,yp=pts[k-1]
      if abs(math.hypot(x-ax-u,y-ay-v)-rad)>.00002 or math.dist(pts[k],pts[k-1])**2>rad*.012 or math.dist(pts[k],pts[i])>1.95*rad or ((xp-ax-u)*(y-yp)-(yp-ay-v)*(x-xp))*det<=0:break
      q=k
    if q-i>=4:
     j=q;e=Edge(GC_MakeArcOfCircle(pt(i),pt((i+j)//2),pt(j)).Value()).Edge()
  ww.Add(e if e else Edge(pt(i),pt(j)).Edge());i=j
 return ww.Wire()
def solid(p,z,h,arc=True):
 f=Face(wire(p.exterior,z,arc),True)
 for l in p.interiors:f.Add(wire(l,z,arc))
 s=BRepPrimAPI_MakePrism(f.Face(),gp_Vec(0,0,h)).Shape()
 if not BRepCheck_Analyzer(s).IsValid():
  if arc:return solid(p,z,h,False)
  raise ValueError(p.bounds)
 return s
def add(name,c,s,z,h,tol=.00003,arc=True):
 for p in parts(s):
  p=orient_polygons(p.simplify(tol))
  groups[name,c].append(solid(p,z,h,arc))
def save(file):
 doc=TDocStd_Document(ES('X'));st=DT.ShapeTool_s(doc.Main());ct=DT.ColorTool_s(doc.Main())
 for (n,c),arr in groups.items():
  b=BRep_Builder();co=TopoDS_Compound();b.MakeCompound(co)
  for s in arr:b.Add(co,s)
  l=st.AddShape(co,False);TDataStd_Name.Set_s(l,ES(n))
  col=Quantity_Color(*[int(c[i:i+2],16)/255 for i in (0,2,4)],Quantity_TOC_sRGB)
  ct.SetColor(l,Quantity_ColorRGBA(col,opacity[n]) if opacity.get(n,1)<1 else col,CT.XCAFDoc_ColorGen)
 instances.write(st,ct)
 wr=STEPCAFControl_Writer();
 if not wr.Transfer(doc) or wr.Write(str(file))!=IFSelect_RetDone:raise ValueError(file)
 print(file,len(groups),sum(map(len,groups.values())))

def applies(p,mode):
    # Earlier projects marked visible lettering as standard + hq.
    modes=p.get("modes",["eda","hq"])
    if not isinstance(modes,list) or not modes or set(modes)-{"eda","hq","standard"}:
        raise ValueError("Check modes for "+p['name'])
    return mode in modes or (mode=="eda" and "standard" in modes)

def set_alpha(key,alpha,mode):
    if not 0<=alpha<=1 or (mode=="eda" and alpha!=1):
        raise ValueError(key+': check alpha, use opaque EDA inlays')
    if key in opacity and opacity[key]!=alpha:
        raise ValueError(key+': use distinct names for different opacity')
    opacity[key]=alpha

def assemble(p,g,h,base,mode="eda"):
    ref=p['name'];color=p.get('color','BBBBBB').strip('#')
    if p.get('ref'):
        x,y,a,side=g['positions'][p['ref']]
        if side.lower()!='top' and not {'xyz','rotation_xyz'}<=p.keys():raise ValueError('Bottom placement requires explicit xyz and rotation_xyz')
    else:x,y,a=0.,0.,0.
    x,y,z=p.get('xyz',[x,y,h])
    rx,ry,rz=p.get('rotation_xyz',[0,0,a])
    q=gp_Quaternion()
    q.SetEulerAngles(gp_EulerSequence.gp_Extrinsic_XYZ,*map(math.radians,(rx,ry,rz)))
    tr=gp_Trsf();tr.SetRotation(q);tr.SetTranslationPart(gp_Vec(x,y,z))
    if p.get('inlays') and mode=='hq':
        raise ValueError(ref+': mark inlays as eda only and provide a separate HQ lens')
    if 'step' not in p:
        set_alpha(ref,float(p.get('alpha',1)),mode)
    if 'step' in p and 'inlays' in p:
        raise ValueError(ref+': define inlays on a local prism')
    if 'step' in p:
        for n,path,shape,col in read(base/p['step']):
            key=ref+' / '+n
            set_alpha(key,float(p.get('alpha',col[1] if col else 1)),mode)
            groups[key,(col[0].lstrip('#') if col and 'color' not in p else color)].append(BRepBuilderAPI_Transform(shape,tr,True).Shape())
        return
    if 'contours' in p:
        shape=union_all([Polygon(a[0],a[1:]) for a in p['contours']])
        height=p['height']
    else:
        w,d,height=p['size'];r=p.get('radius',0)
        if min(w,d,height)<=0 or r<0 or 2*r>min(w,d):raise ValueError(ref)
        shape=box(-w/2+r,-d/2+r,w/2-r,d/2-r)
        if r:shape=shape.buffer(r,24)
        if 'wall' in p:
            t=p['wall']
            if t<=0 or 2*t>=min(w,d):raise ValueError(ref)
            shape=shape-shape.buffer(-t)
    if not shape.is_valid or shape.is_empty or height<=0:raise ValueError(ref)
    # Rectangles in local XY. The inserts replace material within the lens
    # rather than overlaying the face. A shallow pocket keeps the outside Z unchanged.
    if p.get('inlays'):
        depth=float(p.get('inlay_depth',min(.02,height/2)))
        if not 0<depth<height:raise ValueError('inlay depth: '+ref)
        occupied=[]
        for i,(cx,cy,w,d,tint) in enumerate(p['inlays'],1):
            mark=box(cx-w/2,cy-d/2,cx+w/2,cy+d/2)
            if min(w,d)<=0 or not shape.contains_properly(mark) or any(x.intersects(mark) for x in occupied):
                raise ValueError('invalid or overlapping inlay: '+ref)
            occupied.append(mark)
            plug=solid(orient_polygons(mark),height-depth,depth,False)
            groups[ref+' inlay '+str(i),tint.lstrip('#')].append(BRepBuilderAPI_Transform(plug,tr,True).Shape())
        for poly in parts(shape-union_all(occupied)):
            rim=solid(orient_polygons(poly.simplify(.00003)),height-depth,depth)
            groups[ref,color].append(BRepBuilderAPI_Transform(rim,tr,True).Shape())
        height-=depth
    for poly in parts(shape):
        item=solid(orient_polygons(poly.simplify(.00003)),0,height)
        groups[ref,color].append(BRepBuilderAPI_Transform(item,tr,True).Shape())

def target(output,model,tol):
    if not re.fullmatch(r'[A-Za-z0-9]+(?:[_-][A-Za-z0-9]+)*',model) or model.upper().endswith(('_3D','_EDA','_HQ','_SMALL','_STANDARD')):
        raise ValueError('Use the product stem only, e.g. XIAO_CH32X035')
    if not math.isfinite(tol) or tol<=0:raise ValueError('invalid tolerance')
    if output.name==OUTPUT:
        if output.parent.name!=model+'_3D':raise ValueError('Expected <model>_3D/'+OUTPUT)
    elif output.exists():raise FileExistsError('Use a new delivery directory: '+str(output))
    return model+'_3D'

def write_step(dest,mode,work):
    STEPControl_Controller.Init_s()
    if not Interface_Static.SetIVal_s('write.surfacecurve.mode',0):
        raise RuntimeError('pcurve switch unavailable')
    raw=work/(mode+'.raw.stp')
    save(raw)
    subprocess.run([sys.executable,Path(__file__).with_name('compact.py'),raw,dest],check=True)
    raw.unlink()

def deliver(geometry,output,model,populate,up='+Y',tol=.003):
    """Build one high-detail STEP and publish it with its angled preview."""
    from preview import render
    stem=target(output,model,tol)
    here=Path(__file__).resolve().parent
    output=output.absolute()
    if output.name==OUTPUT:
        scratch=initialize(output.parent)/'00-Source'
    else:
        output.parent.mkdir(parents=True,exist_ok=True)
        scratch=output.parent
    with tempfile.TemporaryDirectory(dir=scratch) as tmp:
        work=Path(tmp)
        bundle=work/'delivery'
        bundle.mkdir()
        mode='hq'
        dest=bundle/(stem+'.step')
        groups.clear()
        instances.clear()
        opacity.clear()
        populate(mode)
        write_step(dest,mode,work)
        check=work/mode
        subprocess.run([sys.executable,here/'verify.py',geometry,dest,check,'--tol',str(tol)],check=True)
        report=json.loads((check/'validation.json').read_text())
        if instances.items:
            instances.check(report['linked'])
        print(dest.name,round(dest.stat().st_size/1e6,2),'MB',flush=True)
        render(bundle/(stem+'.step'),bundle/(stem+'.png'),up)
        if output.name==OUTPUT:
            publish(output.parent,bundle)
        else:
            if output.exists():raise FileExistsError(output)
            bundle.rename(output)
    print('Delivered',output)

def populate_board(data,mode):
    c=data['config'];g={k:from_wkb(v) for k,v in data['layers'].items()}
    h=c['thickness'];t=c['skin'];z=c['ink'];colors=c['colors']
    if not 0<t<h/2 or z<=0:raise ValueError('stack')
    if not c.get('separate_mask',False):
        if z>=t:raise ValueError('ink must be thinner than skin')
        # Keep contact planes and outer ink height fixed. Only the coating is implicit.
        add('FR4',colors['mask'],g['board'],z,h-2*z)
        add('Plated barrels',colors['barrel'],g['wall'],z,h-2*z)
        tol=.009 if mode=='hq' else .017
        for i in 'FB':
            level=h-z if i=='F' else 0
            add(i+' pads',colors['pads'],g[i],level,z,.00025)
            silk=(g[i+'silk'] & g[i+'mask']).simplify(tol)
            add(i+' silkscreen',colors['silk'],silk,level,2*z if i=='F' else z,tol,False)
        return
    add('FR4',colors['core'],g['board'],t,h-2*t)
    add('Plated barrels',colors['barrel'],g['wall'],t,h-2*t)
    for i in 'FB':
        level=h-t if i=='F' else 0
        add(i+' pads',colors['pads'],g[i],level,t,.00025)
        if i=='F':add(i+' mask',colors['mask'],g[i+'mask'],level,t,.00025)
        # On the bottom the contact plane is z=0. Recess ink by its own thickness.
        silk=g[i+'silk'] & g[i+'mask']
        if i=='B':
            if z>=t:raise ValueError('bottom silk must fit within skin')
            add('B mask',colors['mask'],g['Bmask'],z,t-z,.00025)
            add('B mask',colors['mask'],g['Bmask']-silk,0,z,.00025)
        add(i+' silkscreen',colors['silk'],silk,h if i=='F' else 0,z,.009 if mode=='hq' else .017,False)

if __name__=='__main__':
    ap=argparse.ArgumentParser()
    ap.add_argument('geometry',type=Path);ap.add_argument('output',type=Path)
    ap.add_argument('--assembly',type=Path)
    ap.add_argument('--pcb',type=Path,help='Same-revision KiCad PCB containing model links')
    ap.add_argument('--library',type=Path,help='KiCad 3dmodels root')
    ap.add_argument('--model',required=True,help='Product stem, e.g. XIAO_CH32X035')
    ap.add_argument('--up',choices=['+Y','-Y','+X','-X'],default='+Y',help='Board direction at top of PNG')
    ap.add_argument('--tol',type=float,default=.003,help='Geometry verification tolerance in mm')
    a=ap.parse_args()
    target(a.output,a.model,a.tol)
    data=json.loads(a.geometry.read_text())
    items=json.loads(a.assembly.read_text())['parts'] if a.assembly else []
    links=models(a.pcb,a.library) if a.pcb else {}
    def populate(mode):
        populate_board(data,mode)
        active=[p for p in items if applies(p,mode)]
        refs=[p.get('ref') or p['name'] for p in active]
        for item,ref in zip(active,refs):
            auto=refs.count(ref)==1 and ref in links and not item.get('inlays')
            if item.get('require_link') or item.get('linked',auto):
                if not a.pcb:raise ValueError('Provide --pcb for '+ref)
                if instances.place(ref,links.get(ref,'no matching footprint'),data,mode):continue
                if item.get('require_link'):raise ValueError('Required PCB link unavailable: '+ref)
            assemble(item,data,data['config']['thickness'],a.assembly.parent,mode)
    deliver(a.geometry,a.output,a.model,populate,a.up,a.tol)
