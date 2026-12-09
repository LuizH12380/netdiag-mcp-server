"""Adaptadores reais (subprocess, socket e HTTP) exercitados só com recursos locais."""

import socket
import ssl
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import ClassVar

import pytest

from netdiag_mcp_server.probes import pinned_fetch, run_command, socket_connect, system_resolve

from .certs import make_certificate, tls_server


class _Handler(BaseHTTPRequestHandler):
    hosts: ClassVar[list[str]] = []

    def do_GET(self):
        _Handler.hosts.append(self.headers.get("Host"))
        if self.path == "/redirect":
            self.send_response(301)
            self.send_header("Location", "/target")
            self.end_headers()
        elif self.path == "/missing":
            self.send_error(404)
        else:
            self.send_response(200)
            self.end_headers()
            self.wfile.write(b"ok")

    def log_message(self, *args):
        pass


@pytest.fixture
def local_server():
    server = ThreadingHTTPServer(("127.0.0.1", 0), _Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    _Handler.hosts = []
    yield server.server_address[1]
    server.shutdown()
    server.server_close()


def test_pinned_fetch_ok(local_server):
    response = pinned_fetch(f"http://127.0.0.1:{local_server}/", "127.0.0.1", 2)
    assert (response.status, response.reason, response.location) == (200, "OK", None)


def test_pinned_fetch_http_error_is_returned(local_server):
    assert pinned_fetch(f"http://127.0.0.1:{local_server}/missing", "127.0.0.1", 2).status == 404


def test_pinned_fetch_does_not_follow_redirects(local_server):
    response = pinned_fetch(f"http://127.0.0.1:{local_server}/redirect", "127.0.0.1", 2)
    assert response.status == 301
    assert response.location == "/target"
    assert len(_Handler.hosts) == 1


def test_pinned_fetch_connects_to_address_not_to_name(local_server):
    # "pinned.test" não existe no DNS: só funciona se a conexão for ao IP informado.
    url = f"http://pinned.test:{local_server}/"
    assert pinned_fetch(url, "127.0.0.1", 2).status == 200
    assert _Handler.hosts == [f"pinned.test:{local_server}"]


def test_pinned_fetch_refused_raises_oserror():
    with socket.create_server(("127.0.0.1", 0)) as listener:
        port = listener.getsockname()[1]
    with pytest.raises(ConnectionRefusedError):
        pinned_fetch(f"http://pinned.test:{port}/", "127.0.0.1", 2)


_HTTP_OK = b"HTTP/1.1 204 No Content\r\nContent-Length: 0\r\nConnection: close\r\n\r\n"


def test_pinned_fetch_https_keeps_sni_host_and_verification(tmp_path):
    certificate = make_certificate(dns_names=("pinned.test",), ip_addresses=())
    with tls_server(certificate, tmp_path, http_response=_HTTP_OK) as server:
        context = ssl.create_default_context(cafile=str(server.ca_path))
        url = f"https://pinned.test:{server.port}/health"
        response = pinned_fetch(url, "127.0.0.1", 3, context=context)
        assert response.status == 204
        assert server.server_names == ["pinned.test"]
        assert server.requests[0].startswith(b"GET /health HTTP/1.1\r\n")
        assert f"Host: pinned.test:{server.port}".encode() in server.requests[0]


def test_pinned_fetch_https_rejects_certificate_for_other_name(tmp_path):
    certificate = make_certificate(dns_names=("other.test",), ip_addresses=())
    with tls_server(certificate, tmp_path, http_response=_HTTP_OK) as server:
        context = ssl.create_default_context(cafile=str(server.ca_path))
        with pytest.raises(ssl.SSLCertVerificationError):
            pinned_fetch(f"https://pinned.test:{server.port}/", "127.0.0.1", 3, context=context)


def test_run_command_captures_output_without_shell():
    result = run_command([sys.executable, "-c", "print('a; echo b')"], 10)
    assert result.returncode == 0
    assert result.stdout.strip() == "a; echo b"


def test_system_resolve_ip_literal_without_network():
    assert system_resolve("127.0.0.1") == ["127.0.0.1"]


def test_socket_connect_to_local_listener():
    with socket.create_server(("127.0.0.1", 0)) as listener:
        port = listener.getsockname()[1]
        assert socket_connect("127.0.0.1", port, 2) is None


def test_socket_connect_refused_on_closed_port():
    with socket.create_server(("127.0.0.1", 0)) as listener:
        port = listener.getsockname()[1]
    with pytest.raises(ConnectionRefusedError):
        socket_connect("127.0.0.1", port, 2)
