"""Edit supplied audio stems. All times are seconds, levels linear."""
from pathlib import Path
import subprocess as sp, argparse,json,wave
import numpy as np,imageio_ffmpeg as ff
p=argparse.ArgumentParser();p.add_argument('sheet',type=Path);p.add_argument('output',type=Path)
a=p.parse_args();s=json.loads(a.sheet.read_text());r=48000;n=round(s['seconds']*r)
base=a.sheet.parent;cache={}
def src(path):
    if path not in cache:
        cache[path]=np.frombuffer(sp.check_output([ff.get_ffmpeg_exe(),'-v','error','-i',str(base/path),'-ac','2','-ar',str(r),'-f','f32le','-']),'<f4').reshape(-1,2)
    return cache[path]
x=np.zeros((n,2))
for clip in s['clips']:
    t=round(clip.get('at',0)*r);start=round(clip.get('in',0)*r)
    if t<0 or t>=n or start<0:raise ValueError(clip)
    z=src(clip['file'])[start:][:min(n-t,round(clip.get('length',n/r)*r))]
    if not len(z):raise ValueError(clip)
    fade=min(len(z)//2,round(clip.get('edge',.004)*r))
    z=z.copy()*clip.get('gain',1)
    if fade:z[:fade]*=np.linspace(0,1,fade)[:,None];z[-fade:]*=np.linspace(1,0,fade)[:,None]
    x[t:t+len(z)]+=z
tail=min(n,round(r*s.get('fade_out',1.8)))
if tail:x[-tail:]*=np.cos(np.linspace(0,np.pi/2,tail))[:,None]**2
peak=np.abs(x).max()
if peak==0:raise ValueError('silent')
with a.output.open('xb') as file,wave.open(file,'wb') as w:
    w.setparams((2,2,r,n,'NONE',''));w.writeframes((x*min(1,.94/peak)*32767).astype('<i2').tobytes())
