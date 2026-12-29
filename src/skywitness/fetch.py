"""Load a page that a user names, without letting anyone reach into this network. ADR 0036."""

import http.client
import ipaddress
import socket
import ssl
import threading
import time
from contextlib import suppress
from urllib.parse import quote, urljoin, urlsplit

PORTS = {"http": 80, "https": 443}
LIMIT_S = 15.0
MAX_BYTES = 5_000_000
MAX_REDIRECTS = 5
HEADERS = {
    "User-Agent": "Mozilla/5.0 (compatible; article-reader)",
    "Accept": "text/html",
    "Accept-Encoding": "identity",
    "Accept-Language": "en",
}
# Others could be slow to read, and an English page has no need for them.
_ENCODINGS = {"iso-8859-1": "cp1252", "latin-1": "cp1252", "windows-1252": "cp1252"}


class PageProblem(ValueError):
    """The text is for the user."""


_NOT_PUBLIC = "This address cannot be opened. Only public web pages work."
_NO_PAGE = "This page cannot be read. Copy the sentence from the article and paste it as a claim."
_NO_ANSWER = "The page did not answer. Copy the sentence from the article and paste it as a claim."


def _is_public(ip: str) -> bool:
    address = ipaddress.IPv4Address(ip)
    return address.is_global and not address.is_multicast


def _public_address(host: str, port: int) -> str:
    """IPv4 only: devices at home often have public IPv6 addresses."""
    try:
        found = socket.getaddrinfo(host, port, socket.AF_INET, socket.SOCK_STREAM)
    except (OSError, UnicodeError):
        found = []
    # The same message for an unknown name, so that nobody can list the names of this network.
    for *_, (ip, *_) in found:
        if _is_public(str(ip)):
            return str(ip)
    raise PageProblem(_NOT_PUBLIC)


def _split(url: str) -> tuple[str, str, int, str]:
    """Scheme, host, port and path."""
    try:
        parts = urlsplit(url)
        port = parts.port
        host = (parts.hostname or "").encode("idna").decode("ascii")
    except ValueError:
        raise PageProblem(_NOT_PUBLIC) from None
    usual = PORTS.get(parts.scheme)
    if not usual or not host or port not in (None, usual) or parts.username or parts.password:
        raise PageProblem(_NOT_PUBLIC)
    path = quote(parts.path or "/", safe="/%:@!$&'()*+,;=~")
    if parts.query:
        path += "?" + quote(parts.query, safe="/%:@!$&'()*+,;=~?")
    return parts.scheme, host, usual, path


def _get(url: str, end: float) -> tuple[str | None, str]:
    """The address of a redirect, or the text of the page."""
    scheme, host, port, path = _split(url)
    # Connect to the address that was checked. A second look-up could give another one.
    connected = socket.create_connection(
        (_public_address(host, port), port), timeout=max(0.1, end - time.monotonic())
    )
    if scheme == "https":
        connected = ssl.create_default_context().wrap_socket(
            connected, server_hostname=host, do_handshake_on_connect=False
        )
    # A timeout counts from the last byte, so a slow page could hold the connection for hours.
    watch = threading.Timer(max(0.0, end - time.monotonic()), _hang_up, [connected])
    watch.daemon = True
    watch.start()
    connection = http.client.HTTPConnection(host, port)
    connection.sock = connected
    try:
        if isinstance(connected, ssl.SSLSocket):
            connected.do_handshake()
        name = host if port in (80, 443) else f"{host}:{port}"
        connection.request("GET", path, headers=HEADERS | {"Host": name})
        answer = connection.getresponse()
        if answer.status in (301, 302, 303, 307, 308) and (goal := answer.headers["Location"]):
            return urljoin(url, goal), ""
        kind = answer.headers.get_content_type()
        packed = answer.headers.get("Content-Encoding", "identity") != "identity"
        if answer.status != 200 or packed or kind not in ("text/html", "application/xhtml+xml"):
            raise PageProblem(_NO_PAGE)
        content = answer.read(MAX_BYTES)
        if time.monotonic() > end:
            raise PageProblem(_NO_ANSWER)
        encoding = _ENCODINGS.get(answer.headers.get_content_charset() or "", "utf-8")
        return None, content.decode(encoding, "replace")
    finally:
        watch.cancel()
        connection.close()
        connected.close()


def _hang_up(connected: socket.socket) -> None:
    with suppress(OSError):  # it was over already
        connected.shutdown(socket.SHUT_RDWR)


def load(url: str) -> str:
    """The HTML of a public page. Raises PageProblem with a message for the user."""
    end = time.monotonic() + LIMIT_S
    goal: str | None = url.strip()
    try:
        for _ in range(MAX_REDIRECTS + 1):
            assert goal is not None
            goal, text = _get(goal, end)
            if goal is None:
                return text
    except PageProblem:
        raise
    except (OSError, http.client.HTTPException, ValueError):  # ValueError: a broken redirect
        raise PageProblem(_NO_ANSWER) from None
    raise PageProblem(_NO_PAGE)
