"""Blender 5 background script. Build a clean scene from a trusted mesh handoff or GLB."""
import argparse, sys, json, math, hashlib
from pathlib import Path
import bpy as b, numpy as np
from mathutils import Vector, Matrix
from math import radians as rad
p=argparse.ArgumentParser()
p.add_argument('source',type=Path);p.add_argument('out',type=Path)
p.add_argument('--film',type=Path,help='shot settings JSON')
p.add_argument('--glb',action='store_true');p.add_argument('--views',type=int,default=0)
a=p.parse_args(sys.argv[sys.argv.index('--')+1:])
cfg=json.loads(a.film.read_text()) if a.film else {}
dst=a.out.resolve();dst.mkdir(parents=True,exist_ok=True)
if (dst/'scene.blend').exists() or (dst/'model.glb').exists():raise FileExistsError(dst)
b.ops.wm.read_factory_settings(use_empty=True)
s=b.context.scene
s.unit_settings.system='METRIC';s.unit_settings.scale_length=.001
s.render.engine='CYCLES';s.cycles.use_denoising=True;s.cycles.samples=8
s.cycles.max_bounces=5;s.cycles.diffuse_bounces=1;s.cycles.glossy_bounces=2
s.cycles.sample_clamp_indirect=3;s.render.film_transparent=True
s.render.image_settings.file_format='PNG';s.render.image_settings.color_mode='RGBA'
s.render.resolution_percentage=100;s.render.fps=int(cfg.get('fps',30))
s.render.resolution_x,s.render.resolution_y=cfg.get('resolution',[1080,1920])
s.view_settings.look='AgX - Medium High Contrast'
s.world=b.data.worlds.new('Soft fill');s.world.color=(.16,.19,.25)
def obj(name,data=None):
    o=b.data.objects.new(name,data);s.collection.objects.link(o);return o
def mat(p):
    t=p['material'];m=b.data.materials.new(p['name']+' '+t);m.use_nodes=True
    bs=next(n for n in m.node_tree.nodes if n.type=='BSDF_PRINCIPLED').inputs
    rgb=(p.get('color') or '#949599').lstrip('#')
    def lin(v):return ((v+.055)/1.055)**2.4 if v>.04045 else v/12.92
    color=tuple(lin(int(rgb[i:i+2],16)/255) for i in (0,2,4))+(1,)
    m.diffuse_color=color;bs['Base Color'].default_value=color
    metal,rough={'gold':(.89,.24),'metal':(.88,.26),'film':(0,.38),'ic':(.04,.57),'pcb':(.18,.34),'ink':(0,.47),'lens':(0,.12)}.get(t,(.04,.39))
    bs['Metallic'].default_value=metal;bs['Roughness'].default_value=rough
    if t=='lens' or p.get('alpha',1)<1:
        bs['Alpha'].default_value=min(.3,p.get('alpha',1));m.surface_render_method='DITHERED'
    return m
parts=[];source=a.source.resolve()
if source.suffix.lower()=='.glb':
    s.unit_settings.scale_length=1
    b.ops.import_scene.gltf(filepath=str(source))
    obs=[(o,o.matrix_world.copy()) for o in s.objects if o.type=='MESH']
    for o,world in obs:
        o.parent=None;o.matrix_world=Matrix.Identity(4)
        o.data=o.data.copy();o.data.transform(Matrix.Scale(1000,4)@world)
        parts.append((o,dict(name=o.name,detachable=o.get('detachable',False),group=o.get('part_group','unmapped'),explode_mm=list(o.get('explode_mm',[0,0,0])),land=o.get('land',1))))
    for old in list(s.objects):
        if old.type!='MESH':b.data.objects.remove(old,do_unlink=True)
    s.unit_settings.scale_length=.001
else:
    m=json.loads(source.read_text())
    if m['schema']!='xiao/1' or m['unit']!='mm':raise ValueError('schema/units')
    mesh=(source.parent/m['mesh_file']).resolve()
    if mesh.parent!=source.parent or hashlib.sha256(mesh.read_bytes()).hexdigest()!=m['mesh_sha256']:raise ValueError('mesh path or hash')
    with np.load(mesh,allow_pickle=False) as bank:
        for item in m['parts']:
            sid=item['mesh'];v=bank[sid+'v'];f=bank[sid+'f']
            if not np.isfinite(v).all() or f.min()<0 or f.max()>=len(v):raise ValueError(sid)
            me=b.data.meshes.new(item['name']);me.from_pydata(v.tolist(),[],f.tolist());me.update()
            o=obj(item['name'],me);o.data.materials.append(mat(item));o['part_id']=item['id']
            if item.get('face_overrides'):
                for color,alpha in item['face_overrides']:me.materials.append(mat(dict(item,color=color,alpha=alpha)))
                me.polygons.foreach_set('material_index',bank[sid+'m']);me.update()
            o['detachable']=item.get('detachable',False);o['part_group']=item['group'];o['ref']=item.get('ref') or ''
            o['explode_mm']=item['explode_mm'];o['land']=float(item.get('land') or 1)
            if item['material']=='lens':o.visible_shadow=False
            parts.append((o,item))
if not parts:raise ValueError('No mesh objects')
b.context.view_layer.update()
verts=np.array([v[:] for o,p in parts for v in o.bound_box])
lo=verts.min(0);hi=verts.max(0);center=Vector((lo+hi)/2);scale=max(hi-lo)
if scale<=0:raise ValueError('zero scale')
print('PARTS',len(parts),'SIZE mm',hi-lo,flush=True)
if a.glb:
    for o,_ in parts:o.scale=(.001,)*3
    b.context.view_layer.update()
    b.ops.export_scene.gltf(filepath=str(dst/'model.glb'),export_format='GLB',export_extras=True,export_animations=False)
    for o,_ in parts:o.scale=(1,)*3
root=obj('Turntable');root.location=center
for o,p in parts:o.parent=root;o.location=-center
camera=obj('Product camera',b.data.cameras.new('Product'));s.camera=camera;camera.data.type='ORTHO';camera.data.clip_start=.01;camera.data.clip_end=scale*100
def pose(o,pos,aim):
    o.location=pos;o.rotation_euler=(Vector(aim)-Vector(pos)).to_track_quat('-Z','Y').to_euler()
def key(o,k,t):o.keyframe_insert(data_path=k,frame=t)
lights=[]
for name,pos,wh,energy,color in [
 ('Key',(-.76,-.59,1.44),(1.1,.72),22,(1,.95,.88)),
 ('Ice rim',(.34,.99,.57),(1.5,.17),28,(.69,.84,1)),
 ('Edge',(1.1,-.17,.43),(.17,1.36),20,(.84,.91,1)),
 ('Lower',(-.7,.13,-.88),(.91,.83),13,(.87,.93,1)),
 ('Travel',(0,0,1.4),(.2,1.1),16,(1,1,1))]:
    light=b.data.lights.new(name,'AREA');light.energy=energy*scale**2;light.color=color
    light.shape='RECTANGLE';light.size,light.size_y=[n*scale for n in wh]
    o=obj(name,light);pose(o,center+Vector(pos)*scale,center);lights.append(o)
pose(camera,center+Vector((0,-.75,1.45))*scale*3,center)
ratio=s.render.resolution_y/s.render.resolution_x
camera.data.ortho_scale=scale*1.5*max(1,ratio)
if a.film:
    fps=s.render.fps;seconds=float(cfg.get('seconds',18.4));N=round(fps*seconds);s.frame_end=N
    start,opened,close,end=cfg.get('explode_fraction',[.15,.23,.34,.52])
    if not 0<start<opened<close<end<1:raise ValueError('shot fractions')
    def frame(v):return round((N-1)*v)+1
    def ease(x):
        x=max(0,min(1,x));return x*x*(3-2*x)
    lift=0;events={}
    for o,p in parts:
        q=cfg.get('overrides',{}).get(p.get('id',o.name),{})
        delta=Vector(q.get('explode_mm',p.get('explode_mm',[0,0,0])))
        if delta.length<1e-6:continue
        if not q.get('detachable',p.get('detachable',False)):raise ValueError('Verify detachment first: '+o.name)
        lift=max(lift,delta.z);land=q.get('land',p.get('land'))
        frac=1 if land is None else float(land)
        if not 0<frac<=1:raise ValueError('land must be in (0,1]')
        outer=p.get('group') in ('shield','film')
        arrive=close+frac*(end-close)
        events.setdefault(frame(arrive),[]).append(o.name)
        for t,u in [(start if outer else start+(opened-start)*.35,0),(opened-(opened-start)*.25 if outer else opened,1),(max(close,arrive-.055),1),(arrive,0)]:
            o.location=-center+u*delta;key(o,'location',frame(t))
    for f in range(1,N+1):
        x=(f-1)/(N-1);u=ease((x-start)/(opened-start))*(1-ease((x-close)/(end-close)))
        finale=ease((x-cfg.get('end_s',seconds)/seconds)/.045)
        az=18+360*ease(x/start)+360*ease((x-opened+.023)/(close-opened+.045))-34*ease((x-end)/(1-end))
        root.rotation_euler.z=rad(az);key(root,'rotation_euler',f)
        if not events:
            u=0
            root.rotation_euler.z=rad(18+360*ease(x/.86))
            key(root,'rotation_euler',f)
        aim=center+Vector((0,0,lift*.45*u))
        angle=rad(24+u*32)
        camera.location=aim+Vector((0,-math.sin(angle),math.cos(angle)))*scale*4
        camera.rotation_euler=(angle,0,0)
        camera.data.ortho_scale=max(1,ratio)*scale*(1.34+.23*u+.14*math.sin(math.pi*min(1,x/start))**2)
        camera.data.ortho_scale*=1+.12*finale
        camera.location.z-=.03*scale*finale
        key(camera,'location',f);key(camera,'rotation_euler',f);key(camera.data,'ortho_scale',f)
        lights[-1].location.x=center.x+scale*.82*math.sin(x*math.tau*2)
        key(lights[-1],'location',f)
    for f,names in events.items():s.timeline_markers.new('Seat '+', '.join(names)[:42],frame=f)
    (dst/'beats.json').write_text(json.dumps([dict(frame=f,time_s=(f-1)/fps,parts=events[f]) for f in sorted(events)],indent=2))
    if not events:print('STATIC ASSEMBLY: set overrides before requesting exploded motion')
    s.frame_set(1)
else:s.frame_end=1
s.render.filepath='//Frames/'
b.ops.wm.save_as_mainfile(filepath=str(dst/'scene.blend'),compress=True)
if a.views:
    if a.film:raise ValueError('Render static views separately')
    s.render.resolution_x=s.render.resolution_y=a.views;s.cycles.samples=5
    camera.data.ortho_scale=scale*1.39
    for n,pos in [('Front',(0,0,1)),('Back',(0,0,-1)),('Side',(1,0,0)),('Hero',(.55,-.95,1.65))]:
        pose(camera,center+Vector(pos)*scale*3,center)
        if n=='Back':camera.rotation_euler=(0,math.pi,0)
        s.render.filepath=str(dst/(n+'.png'));b.ops.render.render(write_still=True)
