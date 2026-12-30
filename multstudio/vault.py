"""Windows generic credentials owned by this editor. No plaintext fallback."""

import ctypes as c
import os
import re
from ctypes import wintypes as w
from .transport import fail, AUTH

UNAVAILABLE = "Недоступен Диспетчер учётных данных Windows / Windows Credential Manager unavailable"


class _Credential(c.Structure):
    _fields_ = [
        ("Flags", w.DWORD),
        ("Type", w.DWORD),
        ("TargetName", w.LPWSTR),
        ("Comment", w.LPWSTR),
        ("LastWritten", w.FILETIME),
        ("CredentialBlobSize", w.DWORD),
        ("CredentialBlob", c.c_void_p),
        ("Persist", w.DWORD),
        ("AttributeCount", w.DWORD),
        ("Attributes", c.c_void_p),
        ("TargetAlias", w.LPWSTR),
        ("UserName", w.LPWSTR),
    ]


def _api(name):
    if os.name != "nt" or not re.fullmatch(r"MultStudioAI/2/[0-9a-f]{64}", name):
        fail(UNAVAILABLE)
    api = c.WinDLL("advapi32", use_last_error=True)
    pointer = c.POINTER(_Credential)
    api.CredReadW.argtypes = [w.LPCWSTR, w.DWORD, w.DWORD, c.POINTER(pointer)]
    api.CredWriteW.argtypes = [pointer, w.DWORD]
    api.CredDeleteW.argtypes = [w.LPCWSTR, w.DWORD, w.DWORD]
    api.CredFree.argtypes = [c.c_void_p]
    api.CredFree.restype = None
    return api


def set_key(name, secret):
    if not isinstance(secret, str) or not re.fullmatch(r"[!-~]{1,1200}", secret):
        fail(AUTH)
    api = _api(name)
    buf = c.create_string_buffer(secret.encode("ascii"))
    try:
        item = _Credential(
            Type=1,
            TargetName=name,
            CredentialBlobSize=len(secret),
            CredentialBlob=c.addressof(buf),
            Persist=2,
            UserName="MultStudio AI",
        )
        if not api.CredWriteW(c.byref(item), 0):
            fail(UNAVAILABLE)
    finally:
        c.memset(buf, 0, c.sizeof(buf))


def get_key(name):
    api = _api(name)
    p = c.POINTER(_Credential)()
    if not api.CredReadW(name, 1, 0, c.byref(p)):
        fail(AUTH)
    try:
        item = p.contents
        if not 1 <= item.CredentialBlobSize <= 1200:
            fail(AUTH)
        raw = c.string_at(item.CredentialBlob, item.CredentialBlobSize)
        if not re.fullmatch(rb"[!-~]+", raw):
            fail(AUTH)
        return raw.decode("ascii")
    finally:
        api.CredFree(p)


def erase(name):
    api = _api(name)
    if not api.CredDeleteW(name, 1, 0) and c.get_last_error() != 1168:
        fail(UNAVAILABLE)
