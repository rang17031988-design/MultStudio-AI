# Windows stock 64-bit CPython. Package LGPL Python modules as editable source.
import hashlib
from pathlib import Path
import sys
import importlib.util
root = Path(SPECPATH).parent
cv = Path(importlib.util.find_spec("cv2").origin)
if cv.name.lower() != 'cv2.pyd' or not cv.is_relative_to(Path(sys.prefix)):
    raise RuntimeError("The isolated source-built vision extension is required")
haar = cv.with_name('haarcascade_frontalface_default.xml')
if hashlib.sha256(haar.read_bytes()).hexdigest() != '0f7d4527844eb514d4a4948e822da90fbb16a34a0bbbbc6adc6498747a5aafb0':
    raise ValueError("Check cascade provenance")
a = Analysis([str(root/'launcher.py')], pathex=[str(root)],
    binaries=[], datas=[(str(haar),'.')],
    hiddenimports=['PySide6.support.deprecated','cv2','numpy'],
    hookspath=[str(root/'packaging'/'hooks')], hooksconfig={}, runtime_hooks=[],
    excludes=['psutil','win32api','win32com','pythoncom','pywintypes','yaml','charset_normalizer','win32pdh','torch','tensorflow','scipy','matplotlib','PIL','tkinter','IPython','PyQt5'],
    module_collection_mode={'PySide6':'py','shiboken6':'py'}, noarchive=False, optimize=0)
pyz = PYZ(a.pure)
exe = EXE(pyz,a.scripts,[],exclude_binaries=True,name='MultStudioAI',
    debug=False,bootloader_ignore_signals=False,strip=False,upx=False,
    console=False,disable_windowed_traceback=False,
    version=str(root/'packaging'/'version.txt'),icon=[str(root/'docs'/'multstudio.ico')])
coll = COLLECT(exe,a.binaries,a.datas,strip=False,upx=False,name='MultStudioAI')
