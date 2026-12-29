"""PCB model resolution and per-occurrence STEP export for verified placements."""
from pathlib import Path
import os,re,math
from step import bounds
from project import sha
from step import (read, explore, TopAbs_FACE, TopLoc_Location, TDataStd_Name,
                  ES, CT, Quantity_ColorRGBA, Quantity_TOC_sRGB)
from OCP.Quantity import Quantity_Color
from OCP.gp import gp_Trsf,gp_Vec,gp_Quaternion,gp_EulerSequence
from OCP.TopoDS import TopoDS_Compound
from OCP.BRep import BRep_Builder

def children(node,key):
    return [v for v in node if isinstance(v,list) and v[:1]==[key]]

def one(node,key,default=None):
    return next(iter(children(node,key)),default or [key,''])

def footprints(pcb):
    stack=[[]]
    for token in re.findall(r'"(?:[^"\\]|\\.)*"|[()]|[^\s()"]+',pcb.read_text(encoding='utf-8-sig')):
        if token=='(':
            stack.append([])
        elif token==')':
            entry=stack.pop()
            if len(stack)==2:
                if entry[:1]==['footprint']:
                    yield entry
            else:stack[-1].append(entry)
        else:
            stack[-1].append(token[1:-1].replace(r'\"','"') if token.startswith('"') else token)
    if len(stack)!=1:raise ValueError('Incomplete PCB file')

def models(pcb,library=None):
    pcb=Path(pcb).resolve()
    roots=[Path(library)] if library else []
    roots += [Path(os.environ[k]) for k in sorted(os.environ,reverse=True)
              if re.fullmatch(r'KICAD\d+_3DMODEL_DIR|KISYS3DMOD',k)]
    roots += [Path(x) for x in ['/Applications/KiCad/KiCad.app/Contents/SharedSupport/3dmodels',
              '/usr/share/kicad/3dmodels','/usr/local/share/kicad/3dmodels']]
    result={}
    for fp in footprints(pcb):
        ref=next((x[2] for x in children(fp,'property')+children(fp,'fp_text')
                  if len(x)>2 and x[1].lower()=='reference'),None)
        if not ref or not re.fullmatch(r'[A-Za-z]+\d+[A-Za-z]*',ref):continue
        if ref in result:raise ValueError('Duplicate footprint '+ref)
        if 'dnp' in one(fp,'attr') or one(fp,'dnp')[1]=='yes':
            result[ref]='DNP'
            continue
        links=[m for m in children(fp,'model') if 'hide' not in m and one(m,'hide')[1]!='yes']
        result[ref]='no unique visible model'
        if len(links)!=1:continue
        m=links[0]
        def vector(key,default):
            xyz=one(one(m,key),'xyz',['xyz',default,default,default])
            return tuple(map(float,xyz[1:]))
        if (one(fp,'layer')[1]!='F.Cu' or vector('scale',1)!=(1,1,1)
                or vector('rotate',0)!=(0,0,0) or children(m,'at') or children(m,'opacity')):
            result[ref]='check side, local transform or opacity'
            continue
        link=m[1].replace(chr(92),'/')
        prefix=re.match(r'^\$\{(KICAD\d+_3DMODEL_DIR|KISYS3DMOD)\}/',link)
        if prefix:
            exact=os.getenv(prefix[1])
            candidates=[r/link[prefix.end():] for r in ([Path(exact)] if exact else [])+roots]
        else:
            candidates=[pcb.parent/link.replace('${KIPRJMOD}',str(pcb.parent))]
        result[ref]='missing STEP for '+link
        for path in candidates:
            if path.suffix.lower()=='.wrl':path=path.with_suffix('.step')
            if path.suffix.lower() not in ('.step','.stp') or not path.is_file():continue
            at=list(map(float,one(fp,'at')[1:4]))
            result[ref]=(path.resolve(),vector('offset',0),at)
            break
    return result

class Instances:
    def __init__(self):
        self.clear()
    def clear(self):
        self.items={}
        self.cache={}
    def place(self,ref,link,data,mode):
        if ref in self.items:raise ValueError('Duplicate instance '+ref)
        if isinstance(link,str):
            if link=='DNP':raise ValueError('Remove DNP '+ref+' from assembly')
            print('Fallback',ref,link)
            return False
        path,offset,at=link
        c=data['config']
        x,y,a,side=data['positions'][ref]
        angle=c['rotation_deg']
        u,v=at[0]-c['origin_mm'][0],-at[1]-c['origin_mm'][1]
        co,sn=math.cos(math.radians(angle)),math.sin(math.radians(angle))
        if side.lower()!='top' or math.dist((x,y),(u*co-v*sn,u*sn+v*co))>.002 or abs(math.remainder(a-angle-(at[2] if len(at)>2 else 0),360))>.01:
            raise ValueError('PCB/position mismatch '+ref)
        if path not in self.cache:
            styles=[];leaves=[]
            for name,chain,shape,tint in read(path,styles=styles):
                leaves.append((shape,list(styles),tint))
            if not leaves:raise ValueError('Empty model '+str(path))
            self.cache[path]=(sha(path),leaves)
        key,leaves=self.cache[path]
        if any(t and t[1]<.9999 for _,styles,_ in leaves for t in styles) and mode=='eda':
            print('Fallback',ref,'transparent model requires EDA representation')
            return False
        rot=gp_Quaternion()
        rot.SetEulerAngles(gp_EulerSequence.gp_Extrinsic_XYZ,0,0,math.radians(a))
        tr=gp_Trsf();tr.SetRotation(rot)
        tr.SetTranslationPart(gp_Vec(x,y,c['thickness'])+gp_Vec(*offset).Transformed(tr))
        self.items[ref]=(key,path,TopLoc_Location(tr))
        return True
    def check(self,actual):
        if actual.keys()!=self.items.keys():raise ValueError('STEP occurrence references changed')
        for ref,(_,path,loc) in self.items.items():
            leaves=self.cache[path][1]
            boxes=[bounds(shape.Moved(loc)) for shape,_,_ in leaves]
            expected=[(min if i<3 else max)(v) for i,v in enumerate(zip(*boxes))]
            colors=sorted({(t[0],round(t[1],4)) for _,styles,_ in leaves for t in styles if t})
            if any(abs(a-b)>1e-5 for a,b in zip(expected,actual[ref]['bounds'])):
                raise ValueError('Instance moved: '+ref)
            if colors!=list(map(tuple,actual[ref]['colors'])):
                raise ValueError('Check face colors: '+ref)

    def write(self,st,ct):
        if not self.items:return
        root=st.NewShape()
        TDataStd_Name.Set_s(root,ES('PCB linked models'))
        definitions={}
        def paint(label,tint):
            rgb,alpha=tint
            color=Quantity_Color(*[int(rgb[i:i+2],16)/255 for i in (1,3,5)],Quantity_TOC_sRGB)
            ct.SetColor(label,Quantity_ColorRGBA(color,alpha),CT.XCAFDoc_ColorSurf)
        for ref,(key,path,loc) in self.items.items():
            if key not in definitions:
                leaves=self.cache[path][1]
                body=TopoDS_Compound();builder=BRep_Builder();builder.MakeCompound(body)
                for shape,_,_ in leaves:builder.Add(body,shape)
                label=st.AddShape(body,False)
                TDataStd_Name.Set_s(label,ES(path.stem))
                for shape,styles,default in leaves:
                    for face,tint in zip(explore(shape,TopAbs_FACE),styles,strict=True):
                        if tint or default:paint(st.AddSubShape(label,face),tint or default)
                definitions[key]=label
            occ=st.AddComponent(root,definitions[key],loc)
            TDataStd_Name.Set_s(occ,ES(ref))
        st.UpdateAssemblies()
        print('PCB instances',len(self.items),'definitions',len(definitions),flush=True)
