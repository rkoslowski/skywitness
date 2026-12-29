"""Pages are loaded from the public internet only, with limits."""

import socket
import threading
import time
from collections.abc import Callable, Iterator
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any

import pytest

from skywitness import fetch
from skywitness.fetch import PageProblem, load

Answer = Callable[[BaseHTTPRequestHandler], None]


def named(monkeypatch: pytest.MonkeyPatch, *ips: str) -> None:
    """Every name leads to these addresses."""

    def look_up(host: str, port: int, *_: Any, **__: Any) -> list[Any]:
        return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", (ip, port)) for ip in ips]

    monkeypatch.setattr(socket, "getaddrinfo", look_up)


@pytest.fixture
def no_connection(monkeypatch: pytest.MonkeyPatch) -> None:
    def connect(*_: Any, **__: Any) -> None:
        raise AssertionError("must not connect")

    monkeypatch.setattr(socket, "create_connection", connect)


@pytest.mark.parametrize(
    "ip",
    [
        "127.0.0.1",
        "0.0.0.0",
        "10.0.0.5",
        "172.16.3.4",
        "192.168.1.1",
        "169.254.169.254",  # where cloud servers keep their keys
        "100.64.0.1",
        "224.0.0.1",
        "255.255.255.255",
    ],
)
@pytest.mark.usefixtures("no_connection")
def test_private_addresses_are_refused(monkeypatch: pytest.MonkeyPatch, ip: str) -> None:
    named(monkeypatch, ip)
    with pytest.raises(PageProblem, match="public"):
        load("https://news.example/fire")


@pytest.mark.parametrize(
    "url",
    [
        "http://localhost/",
        "http://127.0.0.1/",
        "http://2130706433/",  # 127.0.0.1 as one number
        "http://0x7f.1/",
        "http://[::1]/",
        "http://[::ffff:127.0.0.1]/",
    ],
)
@pytest.mark.usefixtures("no_connection")
def test_other_ways_to_write_this_computer_are_refused(url: str) -> None:
    with pytest.raises(PageProblem, match="public"):
        load(url)


@pytest.mark.parametrize(
    "url",
    [
        "file:///etc/passwd",
        "ftp://news.example/a",
        "news.example/a",
        "",
        "https://",
        "https://news.example:8089/v1",  # other services listen on other ports
        "https://news.example:99999/",
        "https://me:secret@news.example/",
        "http://[::1",
        "https://a..b/",
    ],
)
@pytest.mark.usefixtures("no_connection")
def test_only_plain_web_addresses_are_accepted(monkeypatch: pytest.MonkeyPatch, url: str) -> None:
    named(monkeypatch, "93.184.215.14")
    with pytest.raises(PageProblem):
        load(url)


def test_the_connection_goes_to_the_address_that_was_checked(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A second look-up could give another address."""
    named(monkeypatch, "10.0.0.5", "93.184.215.14")
    asked: list[Any] = []

    def connect(address: Any, *_: Any, **__: Any) -> None:
        asked.append(address)
        raise OSError("stop here")

    monkeypatch.setattr(socket, "create_connection", connect)
    with pytest.raises(PageProblem, match="did not answer"):
        load("http://news.example/fire")
    assert asked == [("93.184.215.14", 80)]


@pytest.fixture
def serve(monkeypatch: pytest.MonkeyPatch) -> Iterator[Callable[[Answer], str]]:
    """A web server on this computer, which counts as public for the test."""
    servers = []

    def start(answer: Answer) -> str:
        class Handler(BaseHTTPRequestHandler):
            def do_GET(self) -> None:
                answer(self)

            def log_message(self, format: str, *args: Any) -> None: ...

        server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        servers.append(server)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        monkeypatch.setitem(fetch.PORTS, "http", server.server_port)
        monkeypatch.setattr(fetch, "_is_public", lambda ip: ip == "127.0.0.1")
        return f"http://localhost:{server.server_port}"

    yield start
    for server in servers:
        server.shutdown()
        server.server_close()


def page(content: bytes, kind: str = "text/html; charset=utf-8", **headers: str) -> Answer:
    def answer(request: BaseHTTPRequestHandler) -> None:
        request.send_response(200)
        request.send_header("Content-Type", kind)
        for name, value in headers.items():
            request.send_header(name.replace("_", "-"), value)
        request.end_headers()
        request.wfile.write(content)

    return answer


def test_a_page_is_read_as_text(serve: Callable[[Answer], str]) -> None:
    seen: list[Any] = []

    def answer(request: BaseHTTPRequestHandler) -> None:
        seen.append((request.path, request.headers))
        page("Paüls".encode("latin-1"), "text/html; charset=ISO-8859-1")(request)

    address = serve(answer)
    assert load(f"{address}/Paüls fire?a=1&b=%C3%BC#part") == "Paüls"
    path, headers = seen[0]
    assert path == "/Pa%C3%BCls%20fire?a=1&b=%C3%BC"
    assert headers["Host"] == address.removeprefix("http://")
    assert "Cookie" not in headers


@pytest.mark.parametrize("name", ["utf-7", "punycode", "no-such-thing"])
def test_an_unusual_encoding_is_read_as_utf_8(serve: Callable[[Answer], str], name: str) -> None:
    assert load(serve(page("Paüls".encode(), f"text/html; charset={name}"))) == "Paüls"


def test_a_redirect_is_followed_and_checked_again(serve: Callable[[Answer], str]) -> None:
    goals = {"/old": "/new", "/loop": "/loop", "/inside": "http://192.168.1.1/admin"}
    goals["/broken"] = "http://[::1"

    def answer(request: BaseHTTPRequestHandler) -> None:
        if goal := goals.get(request.path):
            request.send_response(302)
            request.send_header("Location", goal)
            request.end_headers()
        else:
            page(b"arrived")(request)

    address = serve(answer)
    assert load(f"{address}/old") == "arrived"
    with pytest.raises(PageProblem, match="public"):
        load(f"{address}/inside")
    for path in ("/loop", "/broken"):
        with pytest.raises(PageProblem):
            load(address + path)


@pytest.mark.parametrize(
    "answer",
    [
        page(b"%PDF", "application/pdf"),
        page(b"zipped", Content_Encoding="gzip"),
        lambda request: request.send_error(403),
        lambda request: request.wfile.write(b"this is no web server\r\n\r\n"),
    ],
)
def test_what_is_no_page_gets_a_message(serve: Callable[[Answer], str], answer: Answer) -> None:
    with pytest.raises(PageProblem, match="Copy the sentence"):
        load(serve(answer))


def test_a_huge_page_is_cut_off(
    serve: Callable[[Answer], str], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(fetch, "MAX_BYTES", 1000)
    assert len(load(serve(page(b"x" * 500_000)))) == 1000


def test_a_page_that_never_ends_is_given_up(
    serve: Callable[[Answer], str], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(fetch, "LIMIT_S", 0.5)

    def drip(request: BaseHTTPRequestHandler) -> None:
        request.wfile.write(b"HTTP/1.0 200 OK\r\n")
        for _ in range(40):  # each piece in time, but never done
            time.sleep(0.1)
            try:
                request.wfile.write(b"X-More: 1\r\n")
            except OSError:
                return

    begun = time.monotonic()
    with pytest.raises(PageProblem):
        load(serve(drip))
    assert time.monotonic() - begun < 2
