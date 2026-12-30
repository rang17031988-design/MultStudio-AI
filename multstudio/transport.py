"""Direct, one-request HTTP transport. Never forwards redirects, proxy settings or cookies."""

from __future__ import annotations
import http.client
import json
import ipaddress
import re
import socket
import ssl
import time
import urllib.parse
from dataclasses import dataclass
from .project import Problem


class Refused(Problem):
    """Only locally defined public messages can pass the adapter boundary."""


def fail(message):
    raise Refused(message)


ADDRESS = "Проверьте адрес API / Check API base address"
ACCESS = "Подтвердите запрос / Confirm this request"
FORMAT = "Неподходящий ответ модели / Unsupported model response"
NETWORK = "Нет соединения. Проверьте адрес, TLS и срок ожидания / Check address, TLS and timeout"
AUTH = "Проверьте ключ и разрешения / Check credentials and permissions"
MODEL = "Проверьте модель и формат API / Check model and API format"


@dataclass(frozen=True)
class Endpoint:
    host: str
    port: int
    path: str
    local: bool

    @property
    def url(self):
        return (
            ("http://" if self.local else "https://")
            + self.host
            + (f":{self.port}" if self.local or self.port != 443 else "")
            + self.path
        )


def endpoint(value):
    """Literal IPv4 loopback only for local engines. Cloud hosts are ASCII FQDNs."""
    if (
        not isinstance(value, str)
        or len(value) > 320
        or not re.fullmatch(r"[a-zA-Z0-9._:/-]+", value)
    ):
        fail(ADDRESS)
    try:
        p = urllib.parse.urlsplit(value)
        host = p.hostname or ""
        port = p.port if p.port is not None else 443
    except ValueError:
        fail(ADDRESS)
    path = p.path.removesuffix("/")
    if not re.fullmatch(
        r"(?:/[a-zA-Z0-9_-][a-zA-Z0-9._-]{0,62}){0,7}", path
    ) or not re.fullmatch("[a-zA-Z0-9.-]+(?::[0-9]{1,5})?", p.netloc):
        fail(ADDRESS)
    if host in ("127.0.0.1", "localhost"):
        if p.scheme != "http" or port < 1024:
            fail(ADDRESS)
        return Endpoint("127.0.0.1", port, path, True)
    if (
        p.scheme != "https"
        or not (1 <= port <= 65535)
        or len(host) > 253
        or not re.fullmatch(
            r"(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,63}", host
        )
        or host.endswith(
            (".home.arpa", ".localhost", ".internal", ".local", ".lan", ".onion")
        )
    ):
        fail(ADDRESS)
    return Endpoint(host, port, path, False)


def address(e):
    if e.local:
        return "127.0.0.1"
    values = socket.getaddrinfo(e.host + ".", e.port, 0, socket.SOCK_STREAM)
    valid = []
    for row in values:
        ip = ipaddress.ip_address(row[4][0])
        if (
            not ip.is_global
            or ip.is_multicast
            or ip.is_reserved
            or ip.is_loopback
            or ip.is_unspecified
            or ip.is_link_local
        ):
            fail(ADDRESS)
        if ip.version == 6 and (
            ip.ipv4_mapped
            or ip.sixtofour
            or ip.teredo
            or ip in ipaddress.ip_network("64:ff9b::/96")
        ):
            fail(ADDRESS)
        valid.append(ip)
    if not valid:
        fail(ADDRESS)
    return str(min(valid, key=lambda ip: ip.version))


def transfer(e, suffix, headers, body=None, *, ctrl=None, allow_array=False):
    """The socket uses the checked numeric address. TLS verifies the original DNS name."""
    if ctrl:
        ctrl.check()
    try:
        ip = address(e)
        if e.local:
            channel = http.client.HTTPConnection(e.host, e.port, timeout=10)
        else:
            channel = http.client.HTTPSConnection(
                e.host, e.port, timeout=10, context=ssl.create_default_context()
            )
        channel._create_connection = (
            lambda addr, *args, **kwargs: socket.create_connection(
                (ip, e.port), *args, **kwargs
            )
        )
        reply = None
        try:
            channel.connect()
            channel.sock.settimeout((90 if e.local else 45) if body else 12)
            if ctrl:
                ctrl.check()
            raw = (
                None
                if body is None
                else json.dumps(body, ensure_ascii=False, allow_nan=False).encode(
                    "utf-8"
                )
            )
            if raw and len(raw) > 100000:
                fail(FORMAT)
            channel.request(
                "POST" if raw else "GET",
                e.path + suffix,
                body=raw,
                headers={
                    **headers,
                    "Accept": "application/json",
                    "Content-Type": "application/json",
                    "Connection": "close",
                    "Accept-Encoding": "identity",
                },
            )
            reply = channel.getresponse()
            if reply.status in (401, 403):
                fail(AUTH)
            if reply.status in (400, 404, 405, 422):
                fail(MODEL)
            if reply.status == 429:
                fail("Лимит поставщика / Provider limit")
            if 300 <= reply.status < 400:
                fail("Перенаправление запрещено / Redirect refused")
            if reply.status != 200:
                fail(f"HTTP {reply.status}")
            if (
                reply.headers.get_content_type() != "application/json"
                or reply.getheader("Content-Encoding", "identity") != "identity"
            ):
                fail(FORMAT)
            limit = 2_000_000
            declared = reply.length
            if declared is not None and declared > limit:
                fail(FORMAT)
            data = bytearray()
            deadline = time.monotonic() + 45
            while True:
                if ctrl:
                    ctrl.check()
                if time.monotonic() > deadline:
                    fail(NETWORK)
                chunk = reply.read1(65536)
                if not chunk:
                    break
                data.extend(chunk)
                if len(data) > limit:
                    fail(FORMAT)
            if declared is not None and len(data) != declared:
                fail(FORMAT)
            try:
                doc = json.loads(data.decode("utf-8"))
                if allow_array and isinstance(doc, list):
                    return doc
                if not isinstance(doc, dict) or "error" in doc:
                    fail(FORMAT)
                return doc
            except (ValueError, RecursionError):
                fail(FORMAT)
        finally:
            try:
                if reply is not None:
                    reply.close()
            finally:
                channel.close()
    except Refused:
        raise
    except (
        OSError,
        ValueError,
        UnicodeError,
        http.client.HTTPException,
        OverflowError,
    ):
        pass
    fail(NETWORK)
