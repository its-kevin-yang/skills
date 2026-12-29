"""Extract reviewed named leaves in the local frame of the footprint."""
import argparse,json
from pathlib import Path
from OCP.gp import gp_Trsf,gp_Vec
from OCP.BRepBuilderAPI import BRepBuilderAPI_Transform
from step import instances
from build import groups,opacity,save
from project import sha
ap=argparse.ArgumentParser()
ap.add_argument('source',type=Path);ap.add_argument('selection',type=Path);ap.add_argument('dest',type=Path)
a=ap.parse_args()
m=json.loads(a.selection.read_text())
if sha(a.source)!=m['source_sha256']:raise ValueError('selection belongs to a different source')
if a.dest.exists():raise FileExistsError(a.dest)
t=gp_Trsf();t.SetTranslation(gp_Vec(*[-v for v in m['origin_mm']]))
found=0
for uid,n,s,col in instances(a.source,m.get('split_solids',False)):
    if uid not in m.get('exact_ids',[]) and n not in m.get('exact_names',[]):continue
    found+=1
    if col and col[1]<1:opacity[n]=col[1]
    groups[n,col[0].lstrip('#') if col else 'AAAAAA'].append(BRepBuilderAPI_Transform(s,t,True).Shape())
if not found or found!=m['count']:raise ValueError('Check duplicate or missing part names')
save(a.dest)
