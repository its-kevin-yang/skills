"""Per-board inventory without inheriting a previous device's properties."""
from pathlib import Path
import argparse,csv,json,re,collections
from project import save,sha
from gerbonara import GerberFile,ExcellonFile
from gerbonara.utils import MM
p=argparse.ArgumentParser();p.add_argument('gerber',type=Path);p.add_argument('out',type=Path);p.add_argument('--pos',type=Path)
a=p.parse_args();d=a.gerber;job=list(d.glob('*.gbrjob'))
if len(job)>1:raise ValueError('Separate revisions before profiling')
meta=json.loads(job[0].read_text(encoding='utf-8-sig')).get('GeneralSpecs',{}) if job else {}
files={};candidates={};drills=[];toolinfo=[];positions=[]
for n in ['Edge_Cuts']+[s+'_'+k for s in 'FB' for k in ('Cu','Mask','Silkscreen')]:
    opts=list(d.glob('*'+n+'.gbr'))
    candidates[n]=[x.name for x in opts]
    if len(opts)==1:files[n]=opts[0].name
bounds=None
if 'Edge_Cuts' in files:
    pieces=[q for o in GerberFile.open(d/files['Edge_Cuts']).objects for q in o.to_primitives(unit=MM)]
    xy=[(f.x1,f.y1) for f in pieces if hasattr(f,'x1')]+[(f.x2,f.y2) for f in pieces if hasattr(f,'x2')]
    if xy:
        bounds=[round((max(v)+min(v))/2,7) for v in zip(*xy)]
for f in sorted(d.glob('*.drl')):
    x=f.read_text(errors='replace');mixed='TF.FileFunction,MixedPlating' in x
    kind=True if 'TF.FileFunction,Plated,' in x else False if 'TF.FileFunction,NonPlated,' in x else None
    ds=collections.Counter()
    for obj in ExcellonFile.open(f).objects:
        for q in obj.to_primitives(unit=MM):
            ds[round(q.r*2 if hasattr(q,'r') else q.width,6)]+=1
    toolinfo.append({'file':f.name,'diameter_counts':ds,'tool_comments':[l for l in x.splitlines() if 'AperFunction' in l]})
    drills.append(dict(file=f.name,kicad_mixed=mixed,plated=kind,omit_vias=True,ignore_mm=[]))
if a.pos:
    positions=list(csv.DictReader(a.pos.open(encoding='utf-8-sig')))
cfg={'separate_mask':False,'layers':files,'origin_mm':None,'rotation_deg':None,'thickness':None,'skin':None,'ink':None,'plate':None,
     'colors':dict.fromkeys(('mask','core','pads','barrel','silk')),'drills':drills,'parts':[],
     'expected':{},'files_sha256':{x.name:sha(x) for x in d.iterdir() if x.is_file() and x.suffix.lower() in ('.gbr','.gbrjob','.drl')}}
if a.pos:cfg['pos_sha256']=sha(a.pos)
save(a.out/'board.json',cfg)
save(a.out/'inventory.json',dict(job=meta,layer_candidates=candidates,edge_endpoints_center_candidate=bounds,drill_sources=toolinfo,components=positions))
print(meta.get('ProjectId'),len(positions),'placements. Inspect origin, orientation, thickness, materials, via and drill classification before build.')
