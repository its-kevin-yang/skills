"""Benchmark or resume a Cycles sequence. Use separate directories per quality."""
import argparse, sys, time, os, json, hashlib, math
from pathlib import Path
import bpy as b
ap=argparse.ArgumentParser()
ap.add_argument('out',type=Path);ap.add_argument('--device',choices=['CPU','METAL','OPTIX','CUDA','HIP','ONEAPI'],default='CPU')
ap.add_argument('--samples',type=int,default=24);ap.add_argument('--percent',type=int,default=100)
ap.add_argument('--probe',type=int,nargs='+');ap.add_argument('--minutes',type=float,default=20)
ap.add_argument('--ranges',type=Path,help='List of [start,end,max_samples]')
a=ap.parse_args(sys.argv[sys.argv.index('--')+1:])
s=b.context.scene
if not s.camera or a.samples<1 or a.percent<1:raise ValueError('camera or settings')
missing=[p for p in b.utils.blend_paths(absolute=True,packed=False) if p and not Path(p).exists()]
if missing:raise ValueError(missing)
s.render.engine='CYCLES'
if a.device!='CPU':
    pref=b.context.preferences.addons['cycles'].preferences
    pref.compute_device_type=a.device;pref.refresh_devices()
    for d in pref.devices:d.use=d.type==a.device
    if not any(d.use for d in pref.devices):raise RuntimeError('Requested GPU unavailable')
s.cycles.device='CPU' if a.device=='CPU' else 'GPU'
s.cycles.use_denoising=True;s.cycles.denoising_use_gpu=a.device!='CPU'
s.cycles.denoising_prefilter='FAST';s.cycles.use_adaptive_sampling=True;s.cycles.adaptive_threshold=.05
s.render.film_transparent=True;s.render.use_persistent_data=True;s.render.use_border=False
s.render.resolution_percentage=a.percent;s.render.image_settings.file_format='PNG'
s.render.image_settings.color_mode='RGBA';s.render.image_settings.compression=25
out=a.out.resolve();out.mkdir(parents=True,exist_ok=True)
ranges=json.loads(a.ranges.read_text()) if a.ranges else []
fingerprint=[hashlib.sha256(Path(b.data.filepath).read_bytes()).hexdigest(),a.device,a.samples,a.percent,ranges,b.app.version_string]
stamp=out/'settings.json'
if stamp.exists():
    if json.loads(stamp.read_text())!=fingerprint:raise ValueError('Changed scene or render settings. Use a new directory.')
elif any(out.iterdir()):raise FileExistsError(out)
else:stamp.write_text(json.dumps(fingerprint))
times=[];allframes=range(s.frame_start,s.frame_end+1)
for i in a.probe or allframes:
    if i not in allframes:raise ValueError(i)
    dst=out/('%04d.png'%i)
    if dst.exists() and not a.probe:continue
    t=time.monotonic();s.frame_set(i)
    s.cycles.samples=next((n for u,v,n in ranges if u<=i<=v),a.samples)
    s.cycles.adaptive_min_samples=min(6,s.cycles.samples)
    s.render.filepath=str(out/'writing.png')
    b.ops.render.render(write_still=True);os.replace(s.render.filepath,dst)
    dt=time.monotonic()-t;times.append(dt)
    print('FRAME',i,round(dt,3),s.cycles.samples,flush=True)
if a.probe:
    steady=times[1:] or times
    estimate=(times[0]+sum(steady)/len(steady)*(len(allframes)-1))*1.15
    print('Estimated minutes incl. 15% buffer:',round(estimate/60,2),'budget',a.minutes)
    print('Test this sample cap next:',max(1,min(512,math.floor(a.samples*60*a.minutes/estimate))))
