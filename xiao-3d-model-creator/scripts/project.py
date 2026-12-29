"""Local project, environment and immutable component records. Python 3.10+."""
import re, tempfile
import argparse, json, sys, shutil, hashlib, zipfile, os
from pathlib import Path
from importlib.util import find_spec
from importlib.metadata import version, PackageNotFoundError

def sha(path):
    h=hashlib.sha256()
    with Path(path).open('rb') as stream:
        for chunk in iter(lambda:stream.read(1<<20), b''): h.update(chunk)
    return h.hexdigest()

def save(p,d):
    p.parent.mkdir(parents=True,exist_ok=True)
    with p.open('x',encoding='utf8') as f: json.dump(d,f,ensure_ascii=False,indent=2,allow_nan=False)

def doctor():
    print(sys.executable,sys.version.split()[0])
    for cmd,mac in [('blender','Blender.app/Contents/MacOS/Blender'),('kicad-cli','KiCad/KiCad.app/Contents/MacOS/kicad-cli'),('freecadcmd','FreeCAD.app/Contents/Resources/bin/freecadcmd'),('ffmpeg','')]:
        alt=Path('/Applications')/mac
        print(cmd,shutil.which(cmd) or (str(alt) if alt.is_file() else 'missing'))
    for pkg in ('numpy','Pillow','gerbonara','shapely','cadquery-ocp-novtk','imageio-ffmpeg','moderngl'):
        try: print(pkg,version(pkg))
        except PackageNotFoundError:print(pkg,'missing or alternate provider')
    if find_spec('imageio_ffmpeg'):
        import imageio_ffmpeg as ff
        print('ffmpeg fallback',ff.get_ffmpeg_exe())

SUFFIX = '_3D'
FOLDERS = ('00-Source', '01-User_Input', '02-PCB_Gerber', '03-Output')
OUTPUT = FOLDERS[-1]

def root_for(path):
    path = Path(path).expanduser().absolute()
    base = re.sub(r'_(?:3D|Film)$', '', path.name, flags=re.I).strip().replace(' ', '_')
    if not base or base in ('.','..'):
        raise ValueError('Provide the product name')
    if path.parent.name.endswith(('_3D','_Film')) and (path.parent/'00-Source').is_dir():
        raise ValueError('Create independent sibling projects')
    return path.with_name(base + SUFFIX)

def initialize(path):
    root = root_for(path)
    if root.is_symlink() or (root.exists() and any(
            not p.name.startswith('.') and p.name not in FOLDERS for p in root.iterdir())):
        raise ValueError('Choose a new product path or an existing project of this skill')
    for name in FOLDERS:
        child = root/name
        if child.is_symlink():raise ValueError(child)
        child.mkdir(parents=True,exist_ok=True)
    snapshot=root/'00-Source'/'scripts'
    if not snapshot.exists():
        with tempfile.TemporaryDirectory(dir=root/'00-Source') as tmp:
            dest=Path(tmp)/'scripts'
            dest.mkdir()
            for src in Path(__file__).resolve().parent.glob('*.py'):
                shutil.copy2(src,dest/src.name)
            dest.rename(snapshot)
    return root

def publish(root,stage):
    """Replace the current set only after staging succeeds. Preserve prior numbered sets."""
    root = Path(root)
    if root != root_for(root) or not all((root/x).is_dir() and not (root/x).is_symlink() for x in FOLDERS):
        raise ValueError('Initialize this project first')
    out = root/OUTPUT
    stage = Path(stage).resolve()
    if stage.is_relative_to(out.resolve()) or out.resolve().is_relative_to(stage):
        raise ValueError('Use a separate staging folder')
    files = [p for p in stage.iterdir() if not p.name.startswith('.')]
    if not files or any(p.is_symlink() or not p.is_file() or not p.stat().st_size or
                        re.fullmatch(r'v[0-9]+',p.name,re.I) for p in files):
        raise ValueError('Stage a complete, flat set of nonempty files')
    stem=root.name
    if {p.name for p in files}!={stem+'.step',stem+'.png'}:
        raise ValueError('Expected matching EDA STEP, HQ STEP and preview')
    lock = root/'00-Source'/'.publishing'
    lock.mkdir()
    try:
        with tempfile.TemporaryDirectory(dir=root/'00-Source') as temp:
            pending = Path(temp)
            for p in files:
                dst=pending/p.name
                shutil.copy2(p,dst)
                if sha(dst)!=sha(p):raise IOError(p)
            previous=[]
            last=0
            for p in out.iterdir():
                if p.name.startswith('.'):continue
                if p.is_symlink():raise ValueError(p)
                m=re.fullmatch(r'v([0-9]+)',p.name)
                if m and p.is_dir():last=max(last,int(m[1]))
                elif p.is_file():previous.append(p)
                else:raise ValueError('Unexpected directory in output: '+str(p))
            archive=out/('v'+str(last+1))
            if previous:archive.mkdir()
            moves=[]
            try:
                for src,dst in ([(p,archive/p.name) for p in previous]+
                                [(pending/p.name,out/p.name) for p in files]):
                    if dst.exists():raise FileExistsError(dst)
                    src.rename(dst)
                    moves.append((src,dst))
            except BaseException:
                for src,dst in reversed(moves):dst.rename(src)
                if previous:archive.rmdir()
                raise
    finally:
        lock.rmdir()
    return out

def main():
    p=argparse.ArgumentParser(); sub=p.add_subparsers(dest='cmd',required=True)
    sub.add_parser('doctor')
    for name in ('init','publish','pack','register','check'):
        q=sub.add_parser(name);q.add_argument('root',type=Path)
        if name=='publish':q.add_argument('stage',type=Path)
        if name=='pack':
            q.add_argument('output',type=Path);q.add_argument('items',nargs='+')
        if name=='register':
            q.add_argument('file',type=Path);q.add_argument('metadata',type=Path)
    a=p.parse_args()
    if a.cmd=='doctor':return doctor()
    if a.cmd=='init':
        print(initialize(a.root))
        return
    if a.cmd=='publish':
        print(publish(root_for(a.root),a.stage))
        return
    d=a.root.resolve()
    if a.cmd=='pack':
        files=set()
        for item in a.items:
            f=d/item
            if not f.exists() or not f.resolve().is_relative_to(d):raise ValueError(item)
            for x in ([f] if f.is_file() else f.rglob('*')):
                if x.is_symlink() or not x.resolve().is_relative_to(d):raise ValueError(x)
                if x.is_file() and not any(n.startswith('.') or n=='__pycache__' for n in x.relative_to(d).parts) and x.suffix not in ['.blend1','.pyc']:files.add(x.resolve())
        if not files or a.output.resolve() in files:raise ValueError('empty or recursive package')
        with zipfile.ZipFile(a.output,'x',zipfile.ZIP_DEFLATED,compresslevel=4) as z:
            for f in sorted(files): z.write(f,f.relative_to(d))
        with zipfile.ZipFile(a.output) as z:
            if z.testzip(): raise ValueError('ZIP CRC failure')
        print(len(files),sha(a.output))
    elif a.cmd=='register':
        m=json.loads(a.metadata.read_text(encoding='utf8'))
        for k in ('maker','mpn','revision','size_mm','origin','source','license'):
            if not m.get(k):raise ValueError(k)
        if len(m['size_mm'])!=3 or not all(x>0 for x in m['size_mm']):raise ValueError('size_mm')
        h=sha(a.file);m.update(sha256=h,file=a.file.name)
        key=hashlib.sha256(json.dumps([m[k] for k in ('maker','mpn','revision')]).encode()).hexdigest()[:16]
        dest=d/key;dest.mkdir(parents=True,exist_ok=False)
        if a.file.name=='record.json': raise ValueError('reserved name')
        shutil.copyfile(a.file,dest/a.file.name);save(dest/'record.json',m);print(dest)
    else:
        records=sorted(d.glob('*/record.json'))
        if not records:raise ValueError('empty library')
        for path in records:
            m=json.loads(path.read_text(encoding='utf8'));f=(path.parent/m['file']).resolve()
            if f.parent!=path.parent or sha(f)!=m['sha256']:raise ValueError(path)
            print(m['mpn'],m['revision'],m['size_mm'],f)
if __name__=='__main__':main()
