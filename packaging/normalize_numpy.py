"""Build an isolated two-file NumPy overlay for the standard Microsoft x64 runtime.

Use CPython 3.11+ x64 with pefile 2024.8.26. Only the exact upstream Windows
NumPy 2.6.0 CPython 3.14 wheel is accepted. No installed files, signatures,
Microsoft DLLs, wheel contents or Python loader hooks are edited. The two
output extensions must be redistributed with the full NumPy and bundled
third-party notices. This script neither installs nor loads a DLL.
"""
from pathlib import Path
import argparse
import hashlib
import json
import os
import struct
import zipfile

import pefile

WHEEL = 'numpy-2.6.0-cp314-cp314-win_amd64.whl'
WHEEL_HASH = '5b527e3b2b601d6c9cd38ff18bdc06c8a78f22d79f2c691044d0e21302c57774'
ORIGINAL = b'msvcp140-a4c2229bdc2a2a630acdc095b4d86008.dll'
SYSTEM = b'msvcp140.dll'
CRT_HASH = 'a4c2229bdc2a2a630acdc095b4d86008e5c3e3bc7773174354f3da4f5beb9cde'
INIT_HASH = '9ef329728a840f51e628fbd56337e0c60139b2133174718a694c9fbd8fdaa936'
LICENSE = 'numpy-2.6.0.dist-info/licenses/LICENSE.txt'
LICENSE_HASH = '850759a463feeb5ad0b2839861b2ba3ad9e1ef8ecfa8e358b0a2d4cfb6cdaa96'
FILES = {
    'numpy/_core/_multiarray_umath.cp314-win_amd64.pyd': (
        '57c2cb7f8a414be910e98d68cdcb56c6b483b1d3332177342787e978b8ec8dd4',
        'e4162cf4279b8d2e4dc57be7b4822296f86e830c6b6a087bcc4974fb9becdbd6',
        ['?_Xbad_function_call@std@@YAXXZ', '?_Xlength_error@std@@YAXPEBD@Z']
    ),
    'numpy/fft/_pocketfft_umath.cp314-win_amd64.pyd': (
        '695930c98b880b7c1246c6e631e89cd09a218e32df0160de856ebadacc18cee3',
        '4b44e332d2ba4b39724f0acb74dfde5a4e80a2594488dba9daf6f237a26bebc0',
        ['?_Xlength_error@std@@YAXPEBD@Z']
    ),
}
NOTE = """NumPy 2.6.0 for CPython 3.14 x64
Copyright (c) 2005-2026, NumPy Developers. All rights reserved.

RU. В данной сборке изменены только две копии расширений NumPy,
_multiarray_umath и _pocketfft_umath. Для них восстановлено стандартное
имя импорта msvcp140.dll вместо имени DLL, локального для wheel.
Пересчитаны контрольные суммы PE. Код выполнения и условия лицензии
NumPy сохранены. Microsoft DLL не изменялась и в этот набор не входит.
Для Windows требуется поддерживаемый пакет Visual C++ x64 от Microsoft.
См. полный текст лицензии NumPy и уведомления о сторонних компонентах.

EN. This distribution changes only the dependency name in two copies
of the NumPy extensions _multiarray_umath and _pocketfft_umath, restoring
the standard msvcp140.dll lookup in place of the wheel-local name.
PE checksums have been updated. Executable code is unchanged.
No Microsoft library is modified or included in this overlay.
The supported Microsoft Visual C++ x64 runtime is a prerequisite.
See the full NumPy licence and third-party notices supplied separately.

https://numpy.org/doc/stable/license.html
https://learn.microsoft.com/en-us/cpp/windows/latest-supported-vc-redist
"""


def require(ok, message):
    if not ok:
        raise ValueError(message)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def read_pe(data, dirs):
    pe = pefile.PE(data=data, fast_load=True)
    require(pe.FILE_HEADER.Machine == 0x8664 and pe.OPTIONAL_HEADER.Magic == 0x20B, 'Expected PE32+ x64')
    pe.parse_data_directories(directories=dirs)
    return pe


def crt_exports(data):
    with read_pe(data, [0, 2]) as pe:
        require(pe.OPTIONAL_HEADER.DATA_DIRECTORY[4].Size > 0, 'Expected signed CRT with certificate table')
        version = pe.VS_FIXEDFILEINFO[0]
        fields = [version.FileVersionMS, version.FileVersionLS]
        version = [n for f in fields for n in (f >> 16, f & 65535)]
        symbols = {s.name.decode('ascii') for s in pe.DIRECTORY_ENTRY_EXPORT.symbols if s.name and s.address}
        return version, symbols


def imports(pe):
    return [(kind, d.dll.lower(), tuple((s.name, s.ordinal) for s in d.imports))
            for kind in ('DIRECTORY_ENTRY_IMPORT', 'DIRECTORY_ENTRY_DELAY_IMPORT')
            for d in getattr(pe, kind, [])]


def normalize(data, key, required, system_names):
    before_sha, output_sha, expected = FILES[key]
    require(sha(data) == before_sha, 'Unexpected PYD input hash')
    with read_pe(data, [0, 1, 13]) as pe:
        cert = pe.OPTIONAL_HEADER.DATA_DIRECTORY[4]
        require(not cert.Size and not cert.VirtualAddress, 'Signed input rejected')
        require(pe.OPTIONAL_HEADER.CheckSum == pe.generate_checksum(), 'Input PE checksum')
        old = imports(pe)
        jobs = [d for d in pe.DIRECTORY_ENTRY_IMPORT if d.dll == ORIGINAL]
        require(len(jobs) == 1 and data.lower().count(ORIGINAL) == 1, 'Expected one exact CRT import name')
        job = jobs[0]
        require(not any(s.name is None for s in job.imports), 'Ordinal CRT import rejected')
        names = sorted(s.name.decode('ascii') for s in job.imports)
        require(names == expected and set(names) <= required and set(names) <= system_names,
                'CRT export mismatch')
        offset = pe.get_offset_from_rva(job.struct.Name)
        section = pe.get_section_by_rva(job.struct.Name)
        require(section and not (section.Characteristics & 0x20000000), 'Import string must be in a data section')
        require(data[offset:offset+len(ORIGINAL)+1] == ORIGINAL+b'\0', 'Unexpected import data')
        check_pos = pe.OPTIONAL_HEADER.get_field_absolute_offset('CheckSum')
    updated = bytearray(data)
    updated[offset:offset+len(ORIGINAL)] = SYSTEM.ljust(len(ORIGINAL), b'\0')
    with read_pe(bytes(updated), []) as tmp:
        struct.pack_into('<I', updated, check_pos, tmp.generate_checksum())
    output = bytes(updated)
    require(len(output) == len(data), 'Unexpected size change')
    require(all(a == b or offset <= i < offset+len(ORIGINAL) or check_pos <= i < check_pos+4
                for i, (a, b) in enumerate(zip(data, output))), 'Unexpected modification')
    with read_pe(output, [0, 1, 13]) as final:
        require(final.OPTIONAL_HEADER.CheckSum == final.generate_checksum(), 'Output checksum')
        require(imports(final) == [(k, SYSTEM if n == ORIGINAL else n, syms) for k, n, syms in old],
                'Unexpected imports or delay imports')
        require(ORIGINAL not in output.lower(), 'Old import name remains')
    require(sha(output) == output_sha, 'Unexpected PYD output hash')
    return output, dict(path=key, before=before_sha, after=sha(output), symbols=names, signed=False)


def build_overlay(wheel):
    require(pefile.__version__ == '2024.8.26', 'Unexpected pefile version')
    require(os.name == 'nt' and struct.calcsize('P') == 8, 'Native Windows x64 Python required')
    require(wheel.name == WHEEL, 'Unexpected wheel name')
    with wheel.open('rb') as stream:
        require(hashlib.file_digest(stream, 'sha256').hexdigest() == WHEEL_HASH, 'Unexpected wheel SHA-256')
        stream.seek(0)
        with zipfile.ZipFile(stream) as z:
            require(sha(z.read(LICENSE)) == LICENSE_HASH, 'Unexpected NumPy license')
            init = z.read('numpy/__init__.py')
            require(sha(init) == INIT_HASH and b'os.add_dll_directory(libs_dir)' in init, 'Unexpected loader hook')
            require(not any('load-order' in n.lower() or n.lower().endswith('.pth') for n in z.namelist()),
                    'Review wheel loader metadata')
            old_crt = z.read('numpy.libs/' + ORIGINAL.decode())
            require(sha(old_crt) == CRT_HASH, 'Vendored CRT mismatch')
            oldversion, oldsymbols = crt_exports(old_crt)
            system = Path(os.environ['SystemRoot']) / 'System32' / SYSTEM.decode()
            runtime = system.read_bytes()
            newversion, newsymbols = crt_exports(runtime)
            require(newversion[0] == 14 and newversion >= oldversion, 'Use a supported Microsoft runtime')
            paths = [n for n in z.namelist() if n.lower().endswith(('.py', '.pyi', '.pyd', '.dll', '.pth'))]
            refs = {n for n in paths if ORIGINAL in z.read(n).lower()}
            require(refs == set(FILES), 'Unexpected reference in a library or loader')
            outputs = {}
            rows = []
            for n in FILES:
                outputs[n], row = normalize(z.read(n), n, oldsymbols, newsymbols)
                rows.append(row)
            blas = next(n for n in z.namelist() if n.startswith('numpy.libs/scipy_openblas_64-') and n.endswith('.dll'))
            blas_hash = sha(z.read(blas))
    proof = dict(wheel=WHEEL, wheel_sha256=WHEEL_HASH, source='https://pypi.org/project/numpy/2.6.0/',
                 numpy_license_sha256=LICENSE_HASH, init_sha256=INIT_HASH, load_order_files=[],
                 loader='Unchanged os.add_dll_directory(numpy.libs)', modified=rows,
                 previous_name=ORIGINAL.decode(), system_name=SYSTEM.decode(),
                 vendored_version=oldversion, system_version=newversion, system_sha256=sha(runtime),
                 certificate='Table present. Validate publisher and trust separately.',
                 openblas=blas, openblas_sha256=blas_hash)
    return outputs, proof


def verify(internal, outputs, proof):
    require(internal.name == '_internal' and internal.is_dir(), 'Use the packaged _internal directory')
    for n, b in outputs.items():
        require((internal/n).read_bytes() == b, 'Expected normalized NumPy file: '+n)
    require(sha((internal/proof['openblas']).read_bytes()) == proof['openblas_sha256'], 'OpenBLAS missing or changed')
    for p in internal.rglob('*'):
        if not p.is_file():
            continue
        name = p.name.lower()
        require(not (name.startswith('msvcp140') and name.endswith('.dll')), 'Unexpected bundled CRT: '+name)
        if 'numpy' in p.relative_to(internal).as_posix().lower():
            require('load-order' not in name, 'Unexpected loader list')
            if p.suffix.lower() in ('.py', '.pyc', '.pyd', '.dll', '.pth'):
                require(ORIGINAL not in p.read_bytes().lower(), 'Unexpected legacy reference: '+name)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--wheel', type=Path, required=True)
    action = parser.add_mutually_exclusive_group(required=True)
    action.add_argument('--out', type=Path)
    action.add_argument('--verify-internal', type=Path)
    args = parser.parse_args()
    if args.out:
        require(not args.out.exists() and not args.out.is_symlink(), 'Output must be a new directory')
    outputs, proof = build_overlay(args.wheel)
    if args.out:
        args.out.mkdir(exist_ok=False)
        for n, b in outputs.items():
            dest = args.out/n
            dest.parent.mkdir(parents=True, exist_ok=True)
            with dest.open('xb') as f:
                f.write(b)
            require(dest.read_bytes() == b, 'Read-back failed')
        (args.out/'NUMPY-RELINK.json').write_text(json.dumps(proof, indent=2)+'\n', encoding='utf-8', newline='\n')
        (args.out/'NUMPY-MODIFICATION.txt').write_text(NOTE, encoding='utf-8', newline='\n')
    else:
        verify(args.verify_internal, outputs, proof)
    print(json.dumps(proof, indent=2))


if __name__ == '__main__':
    main()
