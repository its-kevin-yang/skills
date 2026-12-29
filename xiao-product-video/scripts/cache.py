"""Extract rigid bodies and camera animation for the draft renderer."""
import bpy as b, sys, numpy as np
from pathlib import Path
dst=Path(sys.argv[sys.argv.index('--')+1])
s=b.context.scene;s.frame_set(s.frame_start)
meshes=[];data={};materials=[]
for o in s.objects:
    if o.type not in ('MESH','FONT','CURVE') or o.hide_render:continue
    m=o.to_mesh();m.calc_loop_triangles()
    if not len(m.loop_triangles):o.to_mesh_clear();continue
    v=np.array([p.co[:] for p in m.vertices],dtype='f')
    t=v[np.array([q.vertices[:] for q in m.loop_triangles])]
    n=np.cross(t[:,1]-t[:,0],t[:,2]-t[:,0]);n/=np.maximum(1e-9,np.linalg.norm(n,axis=1)[:,None])
    slots=np.array([q.material_index for q in m.loop_triangles])
    for idx in np.unique(slots):
        mat=m.materials[int(idx)] if idx<len(m.materials) else None
        rgb=mat.diffuse_color[:3] if mat else (.4,.4,.4);metal=0
        if mat and mat.node_tree:
            bs=next((n.inputs for n in mat.node_tree.nodes if n.type=='BSDF_PRINCIPLED'),None)
            if bs:
                rgb=bs['Base Color'].default_value[:3];metal=bs['Metallic'].default_value
                if bs['Alpha'].default_value<.5 or bs['Transmission Weight'].default_value>.8:continue
        use=slots==idx
        data[str(len(meshes))]=np.hstack([t[use].reshape(-1,3),n[use].repeat(3,0)]).astype('f')
        meshes.append(o);materials.append([*rgb,metal])
    o.to_mesh_clear()
frames=[];eyes=[];matrices=[];lights=[]
for i in range(s.frame_start,s.frame_end+1):
    s.frame_set(i);c=s.camera;dg=b.context.evaluated_depsgraph_get()
    vp=c.calc_matrix_camera(dg,x=s.render.resolution_x,y=s.render.resolution_y)@c.matrix_world.inverted()
    frames.append(np.array(vp));eyes.append(tuple(c.matrix_world.translation))
    matrices.append([np.array(o.matrix_world) if not o.hide_render else np.zeros((4,4)) for o in meshes])
    L=[[*(o.matrix_world.translation),o.data.energy,*o.data.color] for o in s.objects if o.type=='LIGHT' and o.data.type=='AREA' and not o.hide_render]
    if not L:raise ValueError('No area lights: render a low-resolution Cycles draft instead')
    lights.append((L+[[0]*7]*5)[:5])
with dst.open('xb') as f:
    np.savez(f,**data,vp=np.array(frames,'f'),eyes=np.array(eyes,'f'),mats=np.array(matrices,'f'),lights=np.array(lights,'f'),colors=np.array(materials,'f'),fps=s.render.fps/s.render.fps_base)
print('CACHED',len(meshes),len(frames))
