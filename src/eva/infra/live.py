"""Fetches one public https address for a look-up the owner asked for.

It signs in nowhere, sends no cookie, name or reference to this PC, and takes only text up to a
limit. An address inside the home network is refused after its name was looked up, and the same
address is then used, so a name can't lead there in a second try.
"""

from __future__ import annotations

import contextlib
import http.client
import ipaddress
import socket
import ssl
import threading
import time
from collections.abc import Callable
from datetime import datetime
from urllib.parse import urljoin, urlsplit

from eva.core.live.asking import Look
from eva.core.live.sources import SOURCES, Live, LiveError, look
from eva.core.policy.web import typed_address

LONGEST = 2_000_000  # bytes
SECONDS = 12.0
_HOPS = 4
_TEXT = ("application/json", "text/html", "text/plain", "application/xhtml+xml",
         "application/problem+json")  # fmt: skip
TOO_SLOW = "That took too long, so I stopped."
# A network may translate these to IPv4 (RFC 6052). The first kind holds the address it stands for
# at its end; the second is for use inside a network only.
_TRANSLATED = ipaddress.IPv6Network("64:ff9b::/96")
_TRANSLATED_INSIDE = ipaddress.IPv6Network("64:ff9b:1::/48")
NOT_REACHED = "I couldn't reach that service. Check the internet connection and try again."


def _public(address: ipaddress.IPv4Address | ipaddress.IPv6Address) -> bool:
    if isinstance(address, ipaddress.IPv6Address):
        if address in _TRANSLATED:
            return ipaddress.IPv4Address(int(address) & 0xFFFFFFFF).is_global
        if address in _TRANSLATED_INSIDE:
            return False
    return address.is_global


def public_address(host: str) -> str:
    """An address of this host that is on the internet, and not in this home or on this PC."""
    try:
        found = {str(i[4][0]) for i in socket.getaddrinfo(host, 443, type=socket.SOCK_STREAM)}
    except OSError:
        raise LiveError(NOT_REACHED) from None
    if not found or not all(_public(ipaddress.ip_address(a)) for a in found):
        raise LiveError("That address isn't on the public internet, so I don't open it.")
    return sorted(found, key=lambda a: ":" in a)[0]


class _Pinned(http.client.HTTPSConnection):
    """Connects to the address that was checked, and still checks the certificate for the name."""

    def __init__(self, host: str, address: str, context: ssl.SSLContext) -> None:
        super().__init__(host, 443, timeout=SECONDS, context=context)
        self._address, self._tls = address, context
        self.open: socket.socket | None = None  # also after the library has let go of ``sock``

    def connect(self) -> None:
        plain = socket.create_connection((self._address, 443), SECONDS)
        try:
            self.sock = self._tls.wrap_socket(plain, server_hostname=self.host)
        except BaseException:
            plain.close()
            raise


type Get = Callable[[str, str], tuple[int, dict[str, str], bytes]]


class _Fetch:
    """One request on a thread of its own. Whoever waits for it can leave at any moment: a service
    that sends a byte now and then would otherwise hold it, and every later question, for as long
    as it likes."""

    def __init__(self, host: str, target: str) -> None:
        self._host, self._target = host, target
        self._connection: _Pinned | None = None
        self._left = False
        self._result: tuple[int, dict[str, str], bytes] | Exception = LiveError(NOT_REACHED)
        self._thread = threading.Thread(target=self._run, name="eva-fetch", daemon=True)

    def _run(self) -> None:
        try:
            self._connection = _Pinned(
                self._host, public_address(self._host), ssl.create_default_context()
            )
            self._result = _ask(self._connection, self._target, lambda: self._left)
        except Exception as problem:
            self._result = problem

    def wait(self, end: float, canceled: Callable[[], bool]) -> tuple[int, dict[str, str], bytes]:
        self._thread.start()
        while self._thread.is_alive():
            self._thread.join(0.05)
            stopped = canceled()
            if stopped or (time.monotonic() > end and self._thread.is_alive()):
                self._leave()
                raise LiveError("Stopped." if stopped else TOO_SLOW)
        if isinstance(self._result, Exception):
            raise self._result
        return self._result

    def _leave(self) -> None:
        self._left = True
        connection = self._connection
        if connection is not None and (sock := connection.open or connection.sock) is not None:
            # Not the secure socket's own way out, which would wait for the other side.
            with contextlib.suppress(OSError):
                socket.socket.shutdown(sock, socket.SHUT_RDWR)


def _ask(
    connection: _Pinned, target: str, left: Callable[[], bool]
) -> tuple[int, dict[str, str], bytes]:
    answer: http.client.HTTPResponse | None = None
    try:
        connection.connect()
        connection.open = connection.sock
        if left():  # while connecting: nothing is asked any more
            raise LiveError("Stopped.")
        headers = {"User-Agent": "personal-assistant/1.0", "Accept": ", ".join(_TEXT)}
        connection.request("GET", target, headers=headers)
        answer = connection.getresponse()
        parts, size = [], 0
        while not left() and (part := answer.read1(65536)) and size < LONGEST:
            size += len(part)
            parts.append(part)
        facts = {k.casefold(): v for k, v in answer.getheaders()}
        return answer.status, facts, b"".join(parts)[:LONGEST]
    except (OSError, http.client.HTTPException) as problem:
        if isinstance(problem, ssl.SSLError):
            raise LiveError("That site's certificate isn't in order, so I read nothing.") from None
        raise LiveError(NOT_REACHED) from None
    finally:
        if answer is not None:
            answer.close()
        connection.close()


def fetcher(
    hosts: tuple[str, ...], canceled: Callable[[], bool], get: Get | None = None
) -> Callable[[str], bytes]:
    """``hosts``: the only ones it goes to. Empty: any public site, for a page the owner named.
    Everything it fetches together has ``SECONDS``."""
    end = time.monotonic() + SECONDS
    get = get or (lambda host, target: _Fetch(host, target).wait(end, canceled))

    def fetch(url: str) -> bytes:
        for _ in range(_HOPS):
            if canceled():
                raise LiveError("Stopped.")
            checked = typed_address(url)
            parts = urlsplit(checked or "")
            host = parts.hostname or ""
            if checked is None or (hosts and host not in hosts):
                raise LiveError("That led somewhere else, so I read nothing.")
            target = parts.path + (f"?{parts.query}" if parts.query else "")
            status, facts, body = get(host, target)
            if status in (301, 302, 303, 307, 308) and facts.get("location"):
                url = urljoin(checked, facts["location"])
                continue
            if status == 404:
                raise LiveError("They have nothing under that name.")
            if status == 429:
                raise LiveError("That service has had too many questions for now. Try again later.")
            if status != 200:
                raise LiveError(f"The service answered with an error ({status}).")
            if facts.get("content-type", "").partition(";")[0].strip().casefold() not in _TEXT:
                raise LiveError("That isn't a page with text, so I can't read it.")
            return body
        raise LiveError("That address leads from one to the next, so I stopped.")

    return fetch


def ask_online(wanted: Look, now: datetime, canceled: Callable[[], bool]) -> Live:
    """One question to the one service it is for."""
    return look(wanted, now, fetcher(SOURCES[wanted.kind].hosts, canceled))
