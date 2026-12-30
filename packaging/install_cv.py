"""Install the local OpenCV build with two marked iterator include fixes, in a fresh venv only."""
from pathlib import Path
import hashlib
import json
import re
import sys
import shutil
import subprocess
import pefile


def hash_file(path):
    with path.open('rb') as f:
        return hashlib.file_digest(f, 'sha256').hexdigest()


def need(condition, reason):
    if not condition:
        raise ValueError(reason)


def install(work):
    work = work.resolve()
    site = work / 'private/runtime/venv/Lib/site-packages'
    need(sys.prefix.lower() == str(site.parents[1]).lower(), 'Use the dedicated build venv')
    need(sys.version_info[:3] == (3, 14, 11), 'Wrong CPython')
    source = work / 'build/source/opencv'
    tree = work / 'build/cv'
    config = (tree / 'cvconfig.h').read_text('utf8')
    need(not re.search(r'^#define HAVE_(?:PNG|SPNG|IPP\w*|FFMPEG|WEBP|TIFF|JPEG)\b', config, re.M),
         'Unexpected image codec or IPP library')
    artifacts = list(tree.rglob('cv2*.pyd'))
    need(len(artifacts) == 1, 'Expected one new native binding')
    f = artifacts[0]
    sha = hash_file(f)
    xml = source / 'data/haarcascades/haarcascade_frontalface_default.xml'
    need(hash_file(xml) == '0f7d4527844eb514d4a4948e822da90fbb16a34a0bbbbc6adc6498747a5aafb0', 'Unexpected detector')
    target = site / 'cv2.pyd'
    need(not target.exists() and not (site/'cv2').exists(), 'Use a fresh venv')
    # Our own unsigned link output only. Replace the build root in generated
    # diagnostic strings, preserving their lengths, offsets and compiler units.
    # No instruction, import, binary signature or external vendor DLL is edited.
    binary = bytearray(f.read_bytes())
    original = bytes(binary)
    with pefile.PE(data=original,fast_load=True) as image:
        need(image.OPTIONAL_HEADER.DATA_DIRECTORY[4].Size==0, 'Unexpected signature')
        sections = [(s.Name.rstrip(b'\0'), s.PointerToRawData, s.SizeOfRawData)
                    for s in image.sections if not (s.Characteristics & 0x20000000)]
    count = 0
    for name,start,length in sections:
        if name != b'.rdata':
            continue
        for path in (str(work),work.as_posix()):
            needle=path.encode('utf8')
            label=b'/build/multstudio'
            need(len(needle)>=len(label), 'Choose a longer isolated build root')
            repl=label.ljust(len(needle), b'_')
            segment=bytes(binary[start:start+length])
            hits=list(re.finditer(re.escape(needle),segment,re.I))
            for match in hits:
                binary[start+match.start():start+match.end()]=repl
                count+=1
    need(work.name and work.as_posix().encode().lower() not in binary.lower()
         and str(work).lower().encode() not in binary.lower(), 'Build path remains')
    need(not any(x in binary.lower() for x in (b'libpng',b'png_read_info',b'ippicv',b'ippiw')),
         'Unexpected PNG or IPP marker')
    with pefile.PE(data=bytes(binary),fast_load=True)as result:
        result.parse_data_directories(directories=[1])
        imports=sorted({x.dll.decode('ascii')for x in result.DIRECTORY_ENTRY_IMPORT})
        need(all(not re.search(r'png|ipp|libc\+\+|libunwind|libwinpthread',dll,re.I)for dll in imports),
             'Unexpected native import')
        if result.OPTIONAL_HEADER.CheckSum:
            import struct
            pos=result.OPTIONAL_HEADER.get_field_absolute_offset('CheckSum')
            struct.pack_into('<I',binary,pos,result.generate_checksum())
    receipt=dict(source='opencv-python-headless 4.14.0.94 source distribution, opencv/ only',
        library='4.14.0',raw_sha256=sha,normalized_sha256=hashlib.sha256(binary).hexdigest(),
        imports=imports,build_paths_normalized=count,xml_sha256=hash_file(xml),image_codecs=False,
        ipp=False,static=True,compiler='LLVM-MinGW UCRT x86_64 20261215')
    report=work/'qa/vision-native.json'
    report.write_text(json.dumps(receipt,indent=2)+'\n','utf8')
    dest=site/xml.name
    need(not dest.exists(),'Cascade exists')
    with target.open('xb') as out:
        out.write(binary)
    shutil.copyfile(xml,dest)
    test=r"""from pathlib import Path
import cv2 as cv,numpy as np,sys,json,re
assert cv.__version__=='4.14.0' and Path(cv.__file__).resolve()==Path(sys.argv[1])
cv.setNumThreads(2)
b=cv.getBuildInformation()
assert all(x not in b for x in ('libpng','Intel IPP','PNG:'))
assert hasattr(cv.dnn,'readNetFromONNX') and hasattr(cv,'FaceDetectorYN')
assert not hasattr(cv,'imdecode')
assert re.search(r'Protobuf:\s+build \(3\.19\.6\)',b)
assert cv.cvtColor(np.zeros((10,10,3),np.uint8),cv.COLOR_BGR2GRAY).shape==(10,10)
assert cv.matchTemplate(np.zeros((22,20),np.uint8),np.zeros((2,2),np.uint8),cv.TM_CCOEFF_NORMED).shape==(21,19)
print(b)"""
    check = subprocess.run([sys.executable,'-I','-B','-c',test,str(target)],capture_output=True,timeout=60)
    if check.returncode:
        raise RuntimeError(check.stderr.decode('utf8','replace')[-1000:])
    (work/'qa/vision-build.txt').write_bytes(check.stdout)
    print(receipt)


if __name__ == '__main__':
    install(Path(sys.argv[1]))
