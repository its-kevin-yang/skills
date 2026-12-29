"""Compose full RGBA sequences or ModernGL previews with external typography and audio."""
import argparse,json,sys,os,math,subprocess as sp
from pathlib import Path
from functools import lru_cache
import numpy as np
from PIL import Image,ImageFont,ImageDraw,ImageFilter
import imageio_ffmpeg as ff
def ease(v):
    v=min(1,max(0,v));return v*v*(3-2*v)
def verify(path,frames,fps,audio,width,height):
    exe=ff.get_ffmpeg_exe()
    reader=ff.read_frames(str(path))
    try:meta=next(reader)
    finally:reader.close()
    if tuple(meta['size'])!=(width,height) or abs(meta['fps']-fps)>.01:raise ValueError(('unexpected size or frame rate',meta))
    n,d=ff.count_frames_and_secs(str(path))
    if n!=frames or abs(d-frames/fps)>.06:raise ValueError(('duration',n,d))
    raw=sp.check_output([exe,'-v','error','-xerror','-i',str(path),'-map','0:v:0','-vf','scale=72:128','-f','rawvideo','-pix_fmt','rgb24','-'])
    arr=np.frombuffer(raw,'uint8').reshape(-1,128,72,3)
    if len(arr)!=frames:raise ValueError(len(arr))
    blanks=np.where(arr.std((1,2,3))<2)[0]+1
    if audio:
        sound=sp.check_output([exe,'-v','error','-xerror','-i',str(path),'-map','0:a:0','-ac','1','-ar','16000','-f','s16le','-'])
        if abs(len(sound)/32000-d)>.075 or not any(sound):raise ValueError('audio duration or silence')
    print('Decoded',n,'frames',d,'s. Check flat frames:',blanks.tolist()[:25])
    sp.run([exe,'-v','error','-y','-i',str(path),'-vf',f"select='not(mod(n,{max(1,frames//10)}))',scale=216:-2,tile=5x2",'-frames:v','1',str(path.with_suffix('.proof.png'))],check=True)
def main():
    p=argparse.ArgumentParser();p.add_argument('config',type=Path);p.add_argument('source',type=Path)
    p.add_argument('output',type=Path);p.add_argument('--audio',type=Path)
    p.add_argument('--draft-width',type=int,default=540);p.add_argument('--font');p.add_argument('--check',action='store_true')
    a=p.parse_args();cfg=json.loads(a.config.read_text(encoding='utf8'));fps=cfg['fps'];N=round(cfg['seconds']*fps)
    W,H=cfg['resolution'];draft=a.source.suffix=='.npz'
    if draft:W,H=a.draft_width,round(H/W*a.draft_width/2)*2
    if a.check:return verify(a.output,N,fps,a.audio is not None,W,H)
    if a.output.exists():raise FileExistsError(a.output)
    if W%2 or H%2 or N<1:raise ValueError('dimensions and timing')
    if draft:
        from draft import stream
        images=stream(a.source,W,H,N,fps)
    else:
        images=(Image.open(a.source/('%04d.png'%i)) for i in range(1,N+1))
    @lru_cache(None)
    def font(size):
        for filename in (a.font,'/System/Library/Fonts/Supplemental/Arial Bold.ttf','DejaVuSans-Bold.ttf','arialbd.ttf'):
            if not filename:continue
            try:return ImageFont.truetype(filename,size)
            except OSError:pass
        raise ValueError('supply --font')
    assets=Path(__file__).resolve().parent.parent/'assets'
    if cfg.get('logo'):
        logo=Image.open(assets/'Logo.png' if cfg['logo'] is True else a.config.parent/cfg['logo']).convert('RGBA')
        logo=logo.resize((round(.75*W),round(.75*W*logo.height/logo.width)),1)
        if cfg.get('white_logo',True):
            mask=logo.getchannel('A');logo=Image.new('RGBA',logo.size,'white');logo.putalpha(mask)
    y,x=np.mgrid[:320,:180]/np.array([320,180])[:,None,None]
    q=np.exp(-((x-.46)**2*4.7+(y-.45)**2*7))[...,None]
    dark=Image.fromarray(([5,8,11]+q*[32,37,44]).astype('uint8')).resize((W,H),3)
    pale=Image.fromarray(([226,232,234]+q*[28,23,21]).astype('uint8')).resize((W,H),3)
    exe=ff.get_ffmpeg_exe();a.output.parent.mkdir(parents=True,exist_ok=True)
    tmp=a.output.with_suffix('.part.mp4')
    cmd=[exe,'-v','error','-n','-f','rawvideo','-pix_fmt','rgb24','-s',f'{W}x{H}','-r',str(fps),'-i','-']
    if a.audio:cmd+=['-i',str(a.audio),'-map','0:v','-map','1:a:0','-c:a','aac','-b:a','224k']
    cmd+=['-vf','scale=out_color_matrix=bt709:out_range=tv,format=yuv420p','-c:v','libx264','-crf','17' if draft else '14','-preset','veryfast' if draft else 'medium','-bsf:v','h264_metadata=colour_primaries=1:transfer_characteristics=1:matrix_coefficients=1','-movflags','+faststart',str(tmp)]
    proc=None
    try:
        for i,im in enumerate(images):
            if im.size!=(W,H) or im.mode!='RGBA':raise ValueError(('expected RGBA',W,H,im.size,im.mode))
            t=i/fps;end=cfg.get('end_s',cfg['seconds']);bright=any(l<=t<r for l,r in cfg.get('white',[]))
            bg=(pale if bright else dark).copy()
            alpha=im.getchannel('A')
            sh=alpha.resize((180,320)).filter(ImageFilter.GaussianBlur(8)).point(lambda v:v*.48).resize((W,H))
            bg.paste((0,0,0),(0,H//40,W,H+H//40),sh);bg.paste(im,(0,0),alpha)
            def title(text,y,size,color,u):
                if not text or not u:return
                sz=round(size*W);f=font(sz)
                if f.getlength(text)>.91*W:f=font(max(1,int(sz*.91*W/f.getlength(text))))
                m=Image.new('L',(W,H));ImageDraw.Draw(m).text((W//2,round(H*y+(1-u)*.012*H)),text,font=f,fill=round(255*u),anchor='mm')
                shadow=m.resize((W//3,H//3)).filter(ImageFilter.GaussianBlur(W/720)).point(lambda v:v*.42).resize((W,H))
                bg.paste('#001222',(0,3,W,H+3),shadow)
                bg.paste(color,(0,0,W,H),m)
            for row in cfg.get('titles',[]):
                l,r=row['time']
                if l<=t<r:title(row['text'],row.get('y',.14),row.get('scale',.071),row.get('color','#153849' if bright else '#f9fcff'),ease((t-l+.04)/.18)*ease((r-t)/.16))
            if t>=end:
                dt=t-end
                title(cfg.get('offer'),.134,.16,'#BCF143',ease((dt+.025)/.22))
                title(cfg.get('name'),.728,.062,'#163848' if bright else '#eef8fb',ease(dt/.23))
                if cfg.get('logo'):
                    bg.paste(logo,((W-logo.width)//2,round(.80*H)),logo.getchannel('A').point(lambda v:v*ease((dt-.12)/.26)))
            if proc is None:proc=sp.Popen(cmd,stdin=sp.PIPE)
            proc.stdin.write(bg.tobytes())
        if proc is None:raise ValueError('no frames')
        proc.stdin.close()
        if proc.wait():raise RuntimeError('encoding failed')
    finally:
        if proc and proc.poll() is None:proc.terminate();proc.wait()
    verify(tmp,N,fps,bool(a.audio),W,H);os.replace(tmp,a.output)
    os.replace(tmp.with_suffix('.proof.png'),a.output.with_suffix('.proof.png'))
if __name__=='__main__':main()
