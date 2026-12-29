"""Angled orthographic preview from the delivered solids, in board coordinates."""
from PIL import Image, ImageColor
import numpy as np
from step import read, mesh

def raster(tri, width, height):
    # Project onto XY. Interpolate depth along scanlines; no painter-order or
    # triangle-fan assumptions for recessed surfaces, lettering and holes.
    ids = np.zeros((height, width), np.int32)
    zbuf = np.full(ids.shape, -np.inf, np.float32)
    y = tri[:, :, 1]
    starts = np.ceil(y.min(1)).astype(int)
    ends = np.ceil(y.max(1)).astype(int)
    order = starts.argsort()
    offsets = np.searchsorted(starts[order], np.arange(height+1))
    active = np.empty(0, int)
    for row in range(height):
        active = np.concatenate((active, order[offsets[row]:offsets[row+1]]))
        active = active[ends[active] > row]
        if not len(active):
            continue
        above = y[active] > row
        face, edge = np.nonzero(above != np.roll(above, -1, axis=1))
        a = tri[active[face],edge]
        delta = tri[active[face],(edge+1)%3] - a
        hit = (a + delta*((row-a[:,1])/delta[:,1])[:,None]).reshape(-1,2,3)
        left = (hit[:,0,0] > hit[:,1,0]).astype(int)
        k = np.arange(len(hit))
        x, _, z = hit[k,left].T
        end, _, far = hit[k,1-left].T
        first = np.ceil(x).astype(int)
        size = np.ceil(end).astype(int)-first
        i = np.repeat(k,size)
        col = np.arange(len(i)) + (first - size.cumsum() + size)[i]
        depth = (z[i]+(col-x[i])*(far[i]-z[i])/(end[i]-x[i])).astype(np.float32)
        np.maximum.at(zbuf[row],col,depth)
        visible = depth == zbuf[row,col]
        ids[row,col[visible]] = active[i[visible]]+1
    return ids,zbuf

def render(step, path, up='+Y', long_edge=2560):
    glass = []
    faces, colors, bodies, styles = [], [], [], []
    for idx,(name,_,shape,col) in enumerate(read(step,styles=styles),1):
        v,f,pal,ix = mesh(shape,.003,styles,col)
        palette = [col]+pal
        rgb = np.array([ImageColor.getrgb(c[0] if c else '#AAAAAA') for c in palette])
        alpha = np.array([c[1] if c else 1. for c in palette])
        t = v[f].astype(float)
        for _ in range(['+Y','+X','-Y','-X'].index(up)):
            t[:,:,:2] = t[:,:,[1,0]]*[-1,1]
        # Row vectors: clockwise 45 degrees, then tilt the top away around screen X.
        q = 2**-.5
        t = t @ np.array([[q,-.5,.5],[q,.5,-.5],[0,q,q]])
        n = np.cross(t[:,1]-t[:,0],t[:,2]-t[:,0])
        keep = n[:,2]>1e-14
        if not keep.any():
            continue
        n = n[keep]
        n /= np.linalg.norm(n,axis=1)[:,None]
        light = np.clip(.71+.32*n[:,2]-.06*n[:,0]+.065*n[:,1],.48,1.05)
        rgba = np.column_stack((rgb[ix[keep]]*light[:,None],alpha[ix[keep]]))
        opaque = rgba[:,3] >= .9999
        if not opaque.all():
            glass.append((t[keep][~opaque],rgba[~opaque]))
        faces.append(t[keep][opaque])
        colors.append(rgba[opaque,:3])
        bodies.append(np.full(opaque.sum(),idx,dtype=np.int32))
    tri = np.concatenate(faces)
    tri[:,:,1] *= -1
    xy = tri[:,:,:2]
    low,high = xy.min(axis=(0,1)),xy.max(axis=(0,1))
    for layer,_ in glass:
        layer[:,:,1] *= -1
        low = np.minimum(low,layer[:,:,:2].min(axis=(0,1)))
        high = np.maximum(high,layer[:,:,:2].max(axis=(0,1)))
    span = high-low
    dims = np.array([long_edge,round(.8*long_edge)])
    scale = min(1.608*dims[0]/span[0],1.8*dims[1]/span[1])
    for layer in [tri]+[item[0] for item in glass]:
        layer[:,:,:2] = (layer[:,:,:2]-(low+high)/2)*scale + dims - .5
    ids,z = raster(tri,*(dims*2))
    rgb = np.vstack(([[80,80,80]],*colors)).clip(0,255).astype('uint8')[ids]
    labels = np.concatenate(([0],*bodies))[ids]
    # Outline real part boundaries and sharp steps. Never draw mesh diagonals.
    for axis in (0,1):
        lo = (slice(None,-1),slice(None)) if axis==0 else (slice(None),slice(None,-1))
        hi = (slice(1,None),slice(None)) if axis==0 else (slice(None),slice(1,None))
        with np.errstate(invalid='ignore'):
            edge = (labels[lo]!=labels[hi]) | (np.abs(z[lo]-z[hi])>max(.04,4/scale))
        for sl in (lo,hi):
            rgb[sl][edge] = [20,21,25]
    # Composite visible lens fronts over the opaque parts, including LED dies.
    for layer,rgba in sorted(glass,key=lambda item:item[0][:,:,2].mean()):
        origin = np.floor(layer[:,:,:2].min(axis=(0,1))).astype(int)
        w,h = np.ceil(layer[:,:,:2].max(axis=(0,1))).astype(int)-origin+1
        layer[:,:,:2] -= origin
        lid,depth = raster(layer,w,h)
        x,y = origin
        crop = rgb[y:y+h,x:x+w]
        mask = (lid>0) & (depth>z[y:y+h,x:x+w])
        tint = rgba[lid[mask]-1]
        crop[mask] = np.clip(crop[mask]*(1-tint[:,3:])+tint[:,:3]*tint[:,3:],0,255)
    Image.fromarray(rgb).resize(tuple(dims),Image.Resampling.LANCZOS).save(path)
