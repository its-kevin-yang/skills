from pathlib import Path
import re,sys,collections
# Scope: ASCII, single-DATA OpenCascade STEP exported by build.py only.
src=Path(sys.argv[1])
out=Path(sys.argv[2])
if out.exists():raise FileExistsError(out)
header,data=src.read_text().split('DATA;\n',1)
if "Open CASCADE" not in header or data.count("ENDSEC;")!=1 or re.search(r"'[^']*[;][^']*'",' '.join(re.findall(r"'[^']*'",data))):
 raise ValueError("Unsupported STEP dialect or names")
ref=re.compile(r"'[^']*'|#(\d+)")
db={int(k):re.sub(r'\s*\n\s*','',v) for k,v in re.findall(r'#(\d+) = (.*?);',data,re.S)}
if not db or len(db)!=data.split('ENDSEC;')[0].count(';'): raise ValueError('Unexpected STEP formatting')
def kind(s):return s.partition('(')[0]
def ids(s):return [int(v) for v in ref.findall(s) if v]
def replace(s,mp):return ref.sub(lambda m:m[0] if not m[1] else '#'+str(mp.get(int(m[1]),int(m[1]))),s)
def drop(keys):
 for k in keys:del db[k]
def collect():
 used={i for s in db.values() for i in ids(s)}
 return set(db)-used
roots=collect()
print(collections.Counter(kind(db[k]) for k in roots))
remap={k:ids(v)[0] for k,v in db.items() if kind(v)=='SURFACE_CURVE'}
for k,v in db.items():
 if kind(v)=='EDGE_CURVE':db[k]=replace(v,remap)
def prune():
 live=set();stack=list(roots)
 while stack:
  k=stack.pop()
  if k not in live:live.add(k);stack.extend(ids(db[k]))
 drop(set(db)-live)
prune()
print(len(db),collections.Counter(map(kind,db.values())).most_common(20))
for names in [('CARTESIAN_POINT','DIRECTION'),('VECTOR','AXIS2_PLACEMENT_3D'),('PLANE','LINE','CIRCLE','CYLINDRICAL_SURFACE')]:
 seen={};mp={}
 for k,s in db.items():
  if kind(s) in names and seen.setdefault(s,k)!=k:mp[k]=seen[s]
 drop(mp)
 db={k:replace(v,mp) for k,v in db.items()}
freq=collections.Counter(i for s in db.values() for i in ids(s))
nums={k:i for i,k in enumerate(sorted(db,key=lambda k:-freq[k]),1)}
with out.open('x') as f:
 f.write(header+'DATA;\n')
 for k,s in db.items():f.write(f'#{nums[k]}='+replace(s,nums)+';\n')
 f.write('ENDSEC;\nEND-ISO-10303-21;\n')
print(out.stat().st_size)
