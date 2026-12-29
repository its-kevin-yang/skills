"""Read STEP assemblies with OpenCascade XCAF. Export portable mesh data in mm."""
from pathlib import Path
import sys,math,json,re,fnmatch,collections,argparse
from project import sha,save
from OCP.XCAFDoc import XCAFDoc_DocumentTool as DT,XCAFDoc_ColorType as CT
from OCP.TDocStd import TDocStd_Document
from OCP.TCollection import TCollection_ExtendedString as ES
from OCP.TDataStd import TDataStd_Name
from OCP.TDF import TDF_Label
try:from OCP.collections import Sequence_TDF_Label as Labels
except ImportError:from OCP.TDF import TDF_LabelSequence as Labels
from OCP.Quantity import Quantity_ColorRGBA,Quantity_TOC_sRGB
from OCP.STEPCAFControl import STEPCAFControl_Reader
from OCP.IFSelect import IFSelect_RetDone
from OCP.TopExp import TopExp_Explorer
from OCP.TopAbs import TopAbs_SOLID,TopAbs_FACE,TopAbs_REVERSED
from OCP.TopoDS import TopoDS
from OCP.BRepMesh import BRepMesh_IncrementalMesh
from OCP.BRep import BRep_Tool
from OCP.TopLoc import TopLoc_Location
from OCP.BRepCheck import BRepCheck_Analyzer
from OCP.BRepBndLib import BRepBndLib
from OCP.Bnd import Bnd_Box
import numpy as np

def explore(s,typ):
    it=TopExp_Explorer(s,typ)
    while it.More():
        yield it.Current();it.Next()
def bounds(s):
    b=Bnd_Box();BRepBndLib.AddOptimal_s(s,b,False,False)
    if b.IsVoid():raise ValueError('Empty geometry')
    return list(b.CornerMin().Coord()+b.CornerMax().Coord())
def label(l):
    a=TDataStd_Name()
    return a.Get().ToExtString() if l.FindAttribute(TDataStd_Name.GetID_s(),a) else ''
def read(path,split=False,styles=None):
    r=STEPCAFControl_Reader()
    doc=TDocStd_Document(ES('X'));st=DT.ShapeTool_s(doc.Main());ct=DT.ColorTool_s(doc.Main())
    if r.ReadFile(str(path))!=IFSelect_RetDone or not r.Transfer(doc):raise ValueError(path)
    roots=Labels();st.GetFreeShapes(roots)
    def color(shape):
        if shape.IsNull():return
        col=Quantity_ColorRGBA()
        for t in [CT.XCAFDoc_ColorSurf,CT.XCAFDoc_ColorGen]:
            if ct.GetColor(shape,t,col):
                return ['#'+''.join('%02X'%round(255*max(0,min(1,v))) for v in col.GetRGB().Values(Quantity_TOC_sRGB)),col.Alpha()]
    def surface_styles(body,tint):
        if styles is None:return
        styles.clear()
        local={}
        for solid in explore(body,TopAbs_SOLID):
            base_color=color(solid)
            if base_color:
                for face in explore(solid,TopAbs_FACE):local[hash(face)]=base_color
        for face in explore(body,TopAbs_FACE):styles.append(color(face) or local.get(hash(face)) or tint)
    def walk(l,loc,chain,inherited=None):
        inst=label(l);part=l;sh=st.GetShape_s(l);c=color(sh)
        if st.IsReference_s(l):
            part=TDF_Label()
            if not st.GetReferredShape_s(l,part):raise ValueError('missing reference')
            loc=loc.Multiplied(st.GetLocation_s(l))
        base=st.GetShape_s(part);name=label(part) or inst or 'unnamed'
        c=c or color(base) or inherited
        # A shared part has one definition name but a separate PCB reference per occurrence.
        if chain and chain[-1]=='PCB linked models' and re.fullmatch(r'[A-Za-z]+\d+[A-Za-z]*',inst):
            name=inst
        chain=chain+[inst or name]
        if st.IsAssembly_s(part):
            sub=Labels();st.GetComponents_s(part,sub,False)
            for i in range(1,sub.Length()+1):yield from walk(sub.Value(i),loc,chain,c)
        else:
            bodies=list(explore(base,TopAbs_SOLID))
            if split and len(bodies)>1:
                for i,solid in enumerate(bodies,1):
                    tint=color(solid) or next((x for face in explore(solid,TopAbs_FACE) if (x:=color(face))),None) or c
                    surface_styles(solid,tint)
                    yield name,chain+['solid-'+str(i)],solid.Moved(loc),tint
                return
            if not c:
                for typ in (TopAbs_SOLID,TopAbs_FACE):
                    c=next((val for a in explore(base,typ) if (val:=color(a))),None)
                    if c:break
            surface_styles(base,c)
            yield name,chain,base.Moved(loc),c
    for i in range(1,roots.Length()+1):yield from walk(roots.Value(i),TopLoc_Location(),[])
def mesh(shape,tol,styles,default):
    BRepMesh_IncrementalMesh(shape,tol,False,.13,True)
    v=[];f=[];palette=[default];ix=[]
    for j,a in enumerate(explore(shape,TopAbs_FACE)):
        l=TopLoc_Location();tri=BRep_Tool.Triangulation_s(TopoDS.Face(a),l)
        if tri is None:raise ValueError('unmeshed face')
        style=styles[j] if styles else None
        if style and style not in palette:palette.append(style)
        ix.extend([palette.index(style or default)]*tri.NbTriangles())
        n=len(v)-1;t=l.Transformation()
        v.extend(tri.Node(j+1).Transformed(t).Coord() for j in range(tri.NbNodes()))
        d=-1 if a.Orientation()==TopAbs_REVERSED else 1
        f.extend([[n+k for k in tri.Triangle(j+1).Get()[::d]] for j in range(tri.NbTriangles())])
    if not f:raise ValueError('no triangles')
    return np.array(v,'<f4'),np.array(f,'<i4'),palette[1:],np.array(ix,'<i4')
def instances(path,split=False,styles=None):
    counts=collections.Counter()
    for n,chain,s,col in read(path,split,styles):
        key='/'.join(chain);counts[key]+=1
        yield key+'@'+str(counts[key]),n,s,col

def main():
    ap=argparse.ArgumentParser();ap.add_argument('input',type=Path);ap.add_argument('output',type=Path)
    ap.add_argument('--profile',type=Path);ap.add_argument('--tolerance',type=float,default=.006)
    ap.add_argument('--split-solids',action='store_true')
    a=ap.parse_args();d=a.output;d.mkdir(parents=True,exist_ok=True)
    profile=json.loads(a.profile.read_text(encoding='utf8')) if a.profile else {}
    digest=sha(a.input)
    if profile and profile.get('source_sha256')!=digest:
        raise ValueError('Profile is not bound to this STEP. Scan without --profile and review the new inventory.')
    transform=np.array(profile.get('source_to_board',np.eye(4)),dtype=float)
    if transform.shape!=(4,4) or not np.allclose(transform[3],[0,0,0,1]) or not np.allclose(transform[:3,:3].T@transform[:3,:3],np.eye(3)) or np.linalg.det(transform[:3,:3])<.999999:
        raise ValueError('Expected a right handed rigid transform, mm')
    from OCP.gp import gp_Trsf
    from OCP.BRepBuilderAPI import BRepBuilderAPI_Transform
    tr=gp_Trsf();tr.SetValues(*transform[:3].flatten().tolist())
    if a.tolerance<=0:raise ValueError('tolerance')
    m={'schema':'xiao/1','product':a.input.stem,'revision':None,'unit':'mm','datum':None,'evidence':[],'assumptions':[],'interfaces':{},'reviewed':False}
    for k in ('product','revision','datum','evidence','assumptions','interfaces','pcb','reviewed'):
        if k in profile:m[k]=profile[k]
    m['source_to_board']=transform.tolist()
    parts=[];arrays={};bad=[]
    m['split_solids']=a.split_solids or profile.get('split_solids',False)
    styles=[]
    for uid,n,s,col in instances(a.input,m['split_solids'],styles):
        if not np.array_equal(transform,np.eye(4)):s=BRepBuilderAPI_Transform(s,tr,True).Shape()
        sid='p%04d'%len(parts)
        solids=list(explore(s,TopAbs_SOLID));invalid=sum(not BRepCheck_Analyzer(h).IsValid() for h in solids)
        if invalid or not solids:bad.append(uid)
        color,alpha=col or [None,1]
        match=re.match(r'^[A-Z]{1,6}\d+(?=$|[ :._-])',n)
        p=dict(id=uid,name=n,ref=match[0] if match else None,mesh=sid,group='unmapped',material='unknown',color=color,alpha=alpha,
               bounds_mm=bounds(s),solids=len(solids),invalid=invalid,explode_mm=[0,0,0],land=None)
        for rule in profile.get('rules',[]):
            if rule.get('exact_id',uid)==uid and fnmatch.fnmatchcase(n,rule.get('name','*')) and fnmatch.fnmatchcase(uid,rule.get('id','*')):
                for k in ('ref','group','material','color','alpha','explode_mm','land','source','detachable'):
                    if k in rule:p[k]=rule[k]
        p.setdefault('detachable',False)
        if type(p['detachable'])!=bool or len(p['explode_mm'])!=3 or not np.isfinite(p['explode_mm']).all():raise ValueError('Check motion settings for '+uid)
        if not p['detachable'] and any(p['explode_mm']):raise ValueError(uid)
        if p['land'] is not None and not 0<p['land']<=1:raise ValueError('land fraction')
        arrays[sid+'v'],arrays[sid+'f'],palette,ix=mesh(s,a.tolerance,styles,col)
        if palette:
            p['face_overrides']=palette
            arrays[sid+'m']=ix
        parts.append(p)
    if not parts:raise ValueError('empty STEP')
    bb=np.array([p['bounds_mm'] for p in parts]);lo=bb[:,:3].min(0);hi=bb[:,3:].max(0)
    pending=[p['id'] for p in parts if p['group']=='unmapped' or not p['color']]
    if m['reviewed'] and (pending or bad or not m['datum'] or not m['revision']):raise ValueError('Incomplete reviewed profile')
    z=d/'parts.npz'
    if (d/'model_manifest.json').exists():raise FileExistsError('Choose a new revision folder')
    with z.open('xb') as f:np.savez_compressed(f,**arrays)
    m.update(parts=parts,bounds_mm=[*lo,*hi],size_mm=list(hi-lo),source=a.input.name,source_sha256=digest,
             mesh_file=z.name,mesh_sha256=sha(z),mesh_deflection_mm=a.tolerance,unmapped=pending,invalid_or_surface=bad)
    save(d/'model_manifest.json',m)
    if not profile:
        save(d/'profile.json',dict(product=m['product'],split_solids=m['split_solids'],revision=None,source_sha256=digest,source_to_board=transform.tolist(),datum=None,pcb={},evidence=[],assumptions=[],interfaces={},reviewed=False,rules=[]))
    print('parts',len(parts),'solids',sum(p['solids'] for p in parts),'unmapped',len(pending),'review',bad,'size_mm',m['size_mm'])
    if bad:sys.exit(2)
if __name__=='__main__':main()
