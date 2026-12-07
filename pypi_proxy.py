"""CONNECT relay for the experiment's two public PyPI hosts."""
import http.server
import select
import socket


class PackageProxy(http.server.BaseHTTPRequestHandler):
    def do_CONNECT(self):
        if self.path not in ("pypi.org:443", "files.pythonhosted.org:443"):
            self.send_error(403)
            return
        try:
            upstream = socket.create_connection((self.path.split(":")[0], 443), timeout=12)
        except OSError:
            self.send_error(502)
            return
        self.send_response(200)
        self.end_headers()
        with upstream:
            upstream.settimeout(None)
            peers = {self.connection: upstream, upstream: self.connection}
            while peers:
                ready, _, _ = select.select(list(peers), [], [], 45)
                if not ready:
                    return
                for peer in ready:
                    data = peer.recv(65536)
                    if data:
                        peers[peer].sendall(data)
                    else:
                        peers[peer].shutdown(socket.SHUT_WR)
                        del peers[peer]

    def log_message(self, fmt, *args):
        pass


http.server.ThreadingHTTPServer(("0.0.0.0", 3128), PackageProxy).serve_forever()
