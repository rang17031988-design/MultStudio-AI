from pathlib import Path
import sys,os,subprocess,re,shutil,hashlib,zipfile,ctypes
if not __debug__ or len(sys.argv)<3:
 raise SystemExit('Use WORK configure, then WORK build 2')
A=Path(sys.argv[1]).resolve()
src=A/'build/source/opencv'
bb=A/'build/cv'
env=A/'private/runtime'
tool=A/'build/tool'
cc=tool/'llvm-mingw-20261215-ucrt-x86_64/bin'
cmake=tool/'cmake/data/bin/cmake.exe'
ninja=tool/'ninja.exe'
whl=A/'private/sources/ninja-1.13.2-py3-none-win_amd64.whl'
assert hashlib.sha256(whl.read_bytes()).hexdigest()=='1293f4078278b70d0ee4b6cc8f3a9e030656c9b2f59909970343c4fe76070118'
with zipfile.ZipFile(whl)as z:
 data=z.read('ninja-1.13.2.data/scripts/ninja.exe')
 if not ninja.exists():ninja.write_bytes(data)
 assert data==ninja.read_bytes()
py=env/'venv/Scripts/python.exe'
np=env/'venv/Lib/site-packages/numpy/_core/include'
assert py.is_file()and (np/'numpy/arrayobject.h').is_file(),np
assert all(p.is_file()for p in (src/'CMakeLists.txt',cmake,ninja,cc/'clang.exe',cc/'clang++.exe'))
os.environ.update(PATH=os.pathsep.join(map(str,[cc,tool,cmake.parent,py.parent,Path(os.environ['WINDIR'])/'System32',os.environ['WINDIR']])),PYTHONPATH='',PYTHONNOUSERSITE='1',PYTHONDONTWRITEBYTECODE='1',PYTHONUTF8='1',PIP_NO_INDEX='1',CMAKE_BUILD_PARALLEL_LEVEL='2')
bb.mkdir(exist_ok=True)
off='BUILD_SHARED_LIBS BUILD_TESTS BUILD_PERF_TESTS BUILD_EXAMPLES BUILD_DOCS BUILD_JAVA BUILD_opencv_java BUILD_opencv_apps BUILD_opencv_js BUILD_opencv_python2 BUILD_opencv_gapi ENABLE_PRECOMPILED_HEADERS ENABLE_LTO ENABLE_FAST_MATH WITH_ITT WITH_IPP WITH_OPENCL WITH_IPP_A WITH_MSMF WITH_DSHOW WITH_OPENCLAMDBLAS WITH_OPENCLAMDFFT WITH_OPENMP WITH_TBB WITH_PTHREADS_PF WITH_DIRECTX WITH_FFMPEG WITH_GSTREAMER WITH_QT WITH_WIN32UI WITH_EIGEN WITH_VTK WITH_OPENEXR WITH_JPEG WITH_WEBP WITH_PNG WITH_SPNG WITH_TIFF WITH_AVIF WITH_OPENJPEG WITH_LAPACK WITH_OPENGL WITH_CUDA WITH_QUIRC WITH_FLATBUFFERS WITH_OBSENSOR BUILD_opencv_imgcodecs BUILD_opencv_highgui BUILD_opencv_videoio OPENCV_GENERATE_SETUPVARS OPENCV_GENERATE_PKGCONFIG OPENCV_ENABLE_NONFREE PYTHON3_LIMITED_API OPENCV_PYTHON3_VERSION_CHECK'
on='BUILD_opencv_python3 OPENCV_SKIP_PYTHON_LOADER BUILD_PROTOBUF WITH_PROTOBUF BUILD_ZLIB'
opts={k:'OFF' for k in off.split()};opts.update({k:'ON' for k in on.split()})
opts.update(CMAKE_MAKE_PROGRAM=ninja,CMAKE_C_COMPILER=cc/'clang.exe',CMAKE_CXX_COMPILER=cc/'clang++.exe',CMAKE_RC_COMPILER=cc/'windres.exe',CMAKE_BUILD_TYPE='Release',CMAKE_INSTALL_PREFIX=A/'build/stage',CMAKE_POLICY_VERSION_MINIMUM='3.10',BUILD_LIST='core,imgproc,video,calib3d,objdetect,dnn,python3',CPU_BASELINE='SSE2',CPU_DISPATCH='',PYTHON3_EXECUTABLE=py,PYTHON_DEFAULT_EXECUTABLE=py,PYTHON3_INCLUDE_DIR=env/'base/include',PYTHON3_LIBRARY=env/'base/libs/python314.lib',PYTHON3_NUMPY_INCLUDE_DIRS=np,PYTHON3_PACKAGES_PATH=A/'build/stage/python',CMAKE_CXX_FLAGS_RELEASE='-O2 -DNDEBUG -g0 -ffunction-sections -fdata-sections',CMAKE_C_FLAGS_RELEASE='-O2 -DNDEBUG -g0 -ffunction-sections -fdata-sections',CMAKE_MODULE_LINKER_FLAGS='-Wl,--gc-sections -Wl,-s -static -Wl,--no-insert-timestamp',CMAKE_SHARED_LINKER_FLAGS='-Wl,--gc-sections -Wl,-s -static -Wl,--no-insert-timestamp',CMAKE_EXE_LINKER_FLAGS='-static',OPENCV_DOWNLOAD_PATH=A/'build/empty-cache')
def run(args,log):
 with log.open('wb')as f:
  result=subprocess.run(args,cwd=bb,stdout=f,stderr=subprocess.STDOUT,stdin=subprocess.DEVNULL,creationflags=subprocess.CREATE_NO_WINDOW|subprocess.BELOW_NORMAL_PRIORITY_CLASS)
 if result.returncode:
  lines=log.read_text('utf8',errors='replace').splitlines()
  print('\n'.join(l[:290]for l in lines if re.search('error:|CMake Error|FAILED:|fatal error|warning: argument unused',l))[:1200])
  print('\n'.join(l[:210]for l in lines[-8:]))
  raise SystemExit(result.returncode)
if 'configure'in sys.argv:
 run([cmake,'-S',src,'-B',bb,'-G','Ninja',*['-D'+k+'='+str(v).replace('\\','/')for k,v in opts.items()]],A/'qa/cmake.log')
if 'build'in sys.argv:
 assert (bb/'build.ninja').exists()
 conf=(bb/'cvconfig.h').read_text('utf8')
 for key in ['PNG','SPNG','IPP','FFMPEG','JPEG','TIFF','OPENCL','OPENEXR','WEBP','TBB','LAPACK']:
  assert not re.search('^#define HAVE_'+key+r'\b',conf,re.M),key
 assert 'opencv_python3' in (bb/'build.ninja').read_text('utf8')
 run([ninja,'-C',bb,'-j',sys.argv[-1],'-k','2','opencv_python3'],A/'qa/build-cv.log')
 print([f.name for f in bb.rglob('*.pyd')],flush=True)
