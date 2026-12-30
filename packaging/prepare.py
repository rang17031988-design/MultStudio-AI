from pathlib import Path
import sys,os,zipfile,tarfile,shutil,json,hashlib,stat
if not __debug__ or len(sys.argv)!=2:
 raise SystemExit('Run with checks enabled and a fresh absolute work root')
A=Path(sys.argv[1]).resolve()
q=A/'private/sources'
assert len(str(A))>=20 and not (A/'build').exists() and not (A/'private/runtime').exists()
(A/'qa').mkdir(exist_ok=True)
assert shutil.disk_usage(A).free>6*1024**3
def digest(p):
 with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
destinations=[A/'private/runtime/base',None,A/'build/tool',A/'build/tool',A/'build/source',A/'build/tool']
for ix,(n,url,h)in enumerate(json.loads((Path(__file__).with_name('vendors.json')).read_text('utf8'))):
 f=q/n;assert digest(f)==h and f.is_file()and f.parent==q
 d=destinations[ix]
 if d is None:continue
 if f.suffix=='.gz':
  d.mkdir(exist_ok=True,parents=True)
  with tarfile.open(f,'r:gz')as z:
   seen=0
   for entry in z:
    if entry.isdir() or not entry.name.partition('/')[2].startswith('opencv/'):continue
    assert entry.isfile(),entry.name
    name=entry.name.partition('/')[2]
    x=d/name
    assert x.resolve().is_relative_to(d) and ':'not in name and not '\\'in name
    seen+=entry.size
    assert seen<850*1024**2
    x.parent.mkdir(exist_ok=True,parents=True)
    with z.extractfile(entry)as src,x.open('xb')as dst:shutil.copyfileobj(src,dst)
  print('opencv',seen,flush=True)
 else:
  d.mkdir(exist_ok=True,parents=True)
  with zipfile.ZipFile(f)as z:
   assert sum(t.file_size for t in z.infolist())<2500*1024**2
   for t in z.infolist():
    x=d/t.filename
    assert x.is_relative_to(d) and '..' not in x.parts and not x.drive!=d.drive and ':'not in t.filename and not stat.S_ISLNK(t.external_attr>>16)
    if t.is_dir() or (ix in [2,3] and not t.filename.startswith(('ninja/data/','cmake/data/'))):continue
    x.parent.mkdir(exist_ok=True,parents=True)
    with z.open(t)as src,x.open('xb')as dst:shutil.copyfileobj(src,dst)
   print(n,'unpacked',flush=True)
for rel,expected in [
 ('modules/calib3d/src/stereo_geom.cpp','b8feb5ab5e63ea3deb87b56acf821399017c55547fc24ea4e9fdeee8458b15c4'),
 ('modules/python/src2/cv2.cpp','24810b009879cf3fbe6a3383be3e75c56f9ac7311fb11380719fdce8e60f5bdd')]:
 file=A/'build/source/opencv'/rel
 assert digest(file)==expected
 file.write_bytes(b'// Local build change: include the C++ standard header that declares std::back_inserter.\n#include <iterator>\n'+file.read_bytes())
print('Sources verified and prepared.')
