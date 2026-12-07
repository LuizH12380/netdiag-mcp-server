"""Adaptadores reais (subprocess e urllib) exercitados só com recursos locais."""

import socket
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

from netdiag_mcp_server.probes import run_command, socket_connect, system_resolve, urllib_fetch


class _Handler(BaseHTTPRequestHandler):
    def do_GET(self):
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
    yield f"http://127.0.0.1:{server.server_address[1]}"
    server.shutdown()
    server.server_close()


def test_urllib_fetch_ok(local_server):
    response = urllib_fetch(f"{local_server}/", 2)
    assert (response.status, response.reason, response.location) == (200, "OK", None)


def test_urllib_fetch_http_error_is_returned(local_server):
    assert urllib_fetch(f"{local_server}/missing", 2).status == 404


def test_urllib_fetch_does_not_follow_redirects(local_server):
    response = urllib_fetch(f"{local_server}/redirect", 2)
    assert response.status == 301
    assert response.location == "/target"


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
