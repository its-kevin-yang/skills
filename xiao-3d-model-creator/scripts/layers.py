"""Convert Gerber primitives to board-local mm. Measure at the line centre on Edge.Cuts."""
import math, csv, json, re
from pathlib import Path
from shapely.geometry import Point, LineString, Polygon, box
from shapely.ops import polygonize_full
from shapely import union_all, get_parts, set_precision
from gerbonara import GerberFile, ExcellonFile
from gerbonara.utils import MM
from PIL import Image,ImageDraw
import numpy as np

def parts(s,area=1e-7):
    return [p for p in get_parts(s) if p.geom_type=='Polygon' and p.area>area]
def single(d,mask):
    matches=list(d.glob(mask))
    if len(matches)!=1:raise ValueError((mask,matches))
    return matches[0]
def drill_roles(text,spec,count):
    """Match KiCad absolute drill records by tool, never by diameter."""
    mixed=spec.get('kicad_mixed')
    default=spec.get('plated')
    tools={};records=[];current=(None,False);pending=current
    for line in map(str.strip,text.splitlines()):
        if 'TA.AperFunction,' in line:
            fields=line.split('TA.AperFunction,',1)[1].rstrip('*%').split(',')
            pending=({'Plated':True,'NonPlated':False}.get(fields[0]),
                     fields==['Plated','PTH','ViaDrill'])
        elif re.match(r'^T[0-9]+C',line):
            tools[int(line[1:].split('C')[0])]=pending
            pending=(None,False)
        elif re.fullmatch(r'T[0-9]+',line):
            current=tools.get(int(line[1:]),(None,False))
        elif line.startswith(('X','Y')):
            records.append(current)
    if len(records)!=count or (mixed and any(p is None for p,v in records)):
        if mixed:raise ValueError('Mixed PTH/NPTH tools could not be resolved')
        return [(default,False)]*count
    return [(p if mixed else default,via and spec.get('omit_vias',True))
            for p,via in records]

def geometry(d,c,pos=None):
    theta=math.radians(c['rotation_deg']);co=math.cos(theta);sn=math.sin(theta)
    ox,oy=c['origin_mm']
    def xy(x,y):return (round((x-ox)*co-(y-oy)*sn,8),round((x-ox)*sn+(y-oy)*co,8))
    def shapes(n):
        path=single(d,c.get('layers',{}).get(n,'*'+n+'.gbr'))
        for o in GerberFile.open(path).objects:
            yield from o.to_primitives(unit=MM)
    def center(a):
        if type(a).__name__=='Line':return LineString([xy(a.x1,a.y1),xy(a.x2,a.y2)])
        if type(a).__name__!='Arc':raise ValueError('Use line/arc paths for outline and slots')
        u=math.atan2(a.y1-a.cy,a.x1-a.cx);v=math.atan2(a.y2-a.cy,a.x2-a.cx)
        r=math.hypot(a.x1-a.cx,a.y1-a.cy);delta=(v-u)%math.tau or math.tau
        if a.clockwise:delta=delta-math.tau if delta<math.tau else -math.tau
        steps=max(16,math.ceil(abs(delta)*math.sqrt(r/.002)))
        pts=[xy(a.cx+r*math.cos(q),a.cy+r*math.sin(q)) for q in np.linspace(u,u+delta,steps+1)]
        pts[0],pts[-1]=xy(a.x1,a.y1),xy(a.x2,a.y2)
        return LineString(pts)
    def layer(n):
        accum=Polygon();batch=[];dark=True
        def apply():
            group=union_all(batch,grid_size=.00001)
            return accum.union(group) if dark else accum.difference(group)
        for a in shapes(n):
            if a.polarity_dark!=dark:
                accum=apply();batch=[];dark=a.polarity_dark
            k=type(a).__name__
            if k=='Circle':s=Point(*xy(a.x,a.y)).buffer(a.r,32)
            elif k in ('Line','Arc'):s=center(a).buffer(a.width/2,24)
            else:
                p=a.to_arc_poly()
                if p.arc_centers:p=p.approximate_arcs(.0005)
                s=Polygon([xy(x,y) for x,y in p.outline]).buffer(0)
            if not s.is_empty:batch.append(s)
        return apply()
    edges=[set_precision(center(a),.00001) for a in shapes('Edge_Cuts')]
    poly,*errors=polygonize_full(edges)
    if any(not e.is_empty for e in errors) or poly.is_empty:raise ValueError('Unclosed or duplicate Edge.Cuts')
    outline=Polygon()
    for p in poly.geoms:outline=outline.symmetric_difference(Polygon(p.exterior))
    if len(parts(outline))!=1:raise ValueError('Expected one PCB outline, inspect cutouts or panel')
    drills=[];outer=[];check=[]
    for spec in c['drills']:
        path=single(d,spec['file'])
        obs=ExcellonFile.open(path).objects
        flags=drill_roles(path.read_text(errors='replace'),spec,len(obs))
        skipped=0
        for idx,o in enumerate(obs):
            for a in o.to_primitives(unit=MM):
                circle=type(a).__name__=='Circle'
                line=Point(xy(a.x,a.y)) if circle else center(a)
                r=a.r if circle else a.width/2
                dia=round(2*r,6)
                if dia in spec.get('ignore_mm',[]):continue
                plated,via=flags[idx]
                if via and plated is True and circle and outline.contains(line.buffer(r+c['plate'],32)):
                    skipped+=1
                    continue
                if type(plated)!=bool:raise ValueError('Specify plated boolean or kicad_mixed')
                drills.append(line.buffer(r,32))
                if plated:
                    outer.append(line.buffer(r+c['plate'],32))
                    if circle and dia in spec.get('check_mm',[dia]):check.append([line.x,line.y,r])
        print(path.name,'omitted interior ViaDrill holes:',skipped)
    holes=union_all(drills);wall=(union_all(outer)&outline)-holes
    board=(outline-holes)-wall
    data={'outline':outline,'board':board,'wall':wall,'check':check,'positions':{}}
    for i in 'FB':
        mask=layer(i+'_Mask')
        data[i]=((layer(i+'_Cu')&mask)&outline)-holes
        data[i+'mask']=board-mask
        data[i+'silk']=(layer(i+'_Silkscreen')&board)-mask if i+'_Silkscreen' not in c.get('absent',[]) else Polygon()
    if pos:
        for row in csv.DictReader(pos.open(encoding='utf-8-sig')):
            ref=row['Ref']
            if ref in data['positions']:raise ValueError('duplicate '+ref)
            data['positions'][ref]=[*xy(float(row['PosX']),float(row['PosY'])),float(row['Rot'])+c['rotation_deg'],row['Side']]
    return data
def draw(stack,path,back=False):
    l,b,r,t=stack[0][0].bounds;scale=1350/max(r-l,t-b);size=(round((r-l)*scale)+50,round((t-b)*scale)+50)
    im=Image.new('RGB',size,'#e1e6eb')
    for g,color in stack:
        mask=Image.new('1',size);pen=ImageDraw.Draw(mask)
        for p in sorted(parts(g),key=lambda p:-p.area):
            for j,ring in enumerate([p.exterior,*p.interiors]):
                pen.polygon([(25+round((r-x if back else x-l)*scale),25+round((t-y)*scale)) for x,y in ring.coords],fill=int(j==0))
        im.paste('#'+color,mask=mask)
    im.save(path)
if __name__=='__main__':
    import argparse
    from shapely import to_wkb
    from project import save,sha
    ap=argparse.ArgumentParser();ap.add_argument('gerber',type=Path);ap.add_argument('config',type=Path);ap.add_argument('out',type=Path);ap.add_argument('--pos',type=Path)
    a=ap.parse_args();c=json.loads(a.config.read_text())
    for name,digest in c.get('files_sha256',{}).items():
        if Path(name).name!=name or not (a.gerber/name).exists() or sha(a.gerber/name)!=digest:raise ValueError('Board profile mismatch: '+name)
    if a.pos and c.get('pos_sha256') and c['pos_sha256']!=sha(a.pos):raise ValueError('Wrong placement revision')
    if any(c.get(k) is None for k in ['skin','ink','thickness','rotation_deg','origin_mm','plate']) or None in c['colors'].values():raise ValueError('Complete this board profile first')
    g=geometry(a.gerber,c,a.pos)
    x,y,u,v=g['outline'].bounds;stats={'checked_holes':len(g['check']),'outline_mm':[u-x,v-y]}
    d=a.out;d.mkdir(parents=True,exist_ok=True)
    for i in 'FB':
        stats[i]=len(parts(g[i],.0001))
        draw([(g['outline'],c['colors']['core']),(g[i+'mask'],c['colors']['mask']),(g['wall'],c['colors']['barrel']),(g[i],c['colors']['pads']),(g[i+'silk'],c['colors']['silk'])],d/(i+'.png'),i=='B')
    print(stats)
    for k,v in c.get('expected',{}).items():
        if not np.allclose(stats[k],v,atol=.001,rtol=0):raise ValueError((k,stats[k],v))
    save(d/'geometry.json',dict(stats=stats,config=c,layers={k:to_wkb(v,hex=True) for k,v in g.items() if k not in ('positions','check')},positions=g['positions'],check=g['check']))
