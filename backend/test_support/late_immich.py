"""An Immich that answers uploads late: passes everything on to the real one.

Immich writes an uploaded file to disk completely (fsync) before it answers.
On a busy NAS that takes minutes for a video of several GB (live 2026-12-17,
MA-2026-95430). Here the answer is held back instead: the real Immich has the
asset, the client does not know yet. Content Immich recognises by the
``x-immich-checksum`` header is not written, so that answer is not late
(measured on Immich 3.4.3).

    async with LateImmich(upstream, delay=4) as late:
        ... late.url ...; late.uploads
"""
import http.client
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlsplit

_HOP = {"connection", "keep-alive", "transfer-encoding", "host", "content-length"}


class LateImmich:
    def __init__(self, upstream: str, *, delay: float, lose: bool = False):
        self.upstream = urlsplit(upstream)
        self.delay = delay
        self.lose = lose  # the file never arrives in Immich, and no answer comes
        self.uploads: list[dict] = []

    async def __aenter__(self):
        outer = self

        class Handler(BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.1"

            def log_message(self, *_args):
                pass

            def _pass_on(self):
                body = self._read_body()
                is_upload = self.command == "POST" and self.path == "/api/assets"
                entry = {"bytes": len(body), "checksum": self.headers.get("x-immich-checksum")}
                if is_upload:
                    outer.uploads.append(entry)
                    if outer.lose:
                        time.sleep(outer.delay)
                        self.close_connection = True
                        return
                conn = http.client.HTTPConnection(outer.upstream.hostname, outer.upstream.port or 80, timeout=60)
                try:
                    conn.request(self.command, self.path, body=body,
                                 headers={k: v for k, v in self.headers.items() if k.lower() not in _HOP})
                    resp = conn.getresponse()
                    data = resp.read()
                finally:
                    conn.close()
                if is_upload:
                    entry["status"] = resp.status
                    if not (entry["checksum"] and resp.status == 200):
                        time.sleep(outer.delay)
                try:
                    self.send_response(resp.status)
                    for k, v in resp.getheaders():
                        if k.lower() not in _HOP:
                            self.send_header(k, v)
                    self.send_header("Content-Length", str(len(data)))
                    self.end_headers()
                    self.wfile.write(data)
                except OSError:
                    self.close_connection = True  # the client has given up

            def _read_body(self) -> bytes:
                if "chunked" in (self.headers.get("Transfer-Encoding") or "").lower():
                    parts = []
                    while size := int(self.rfile.readline().split(b";")[0], 16):
                        parts.append(self.rfile.read(size))
                        self.rfile.readline()
                    self.rfile.readline()
                    return b"".join(parts)
                return self.rfile.read(int(self.headers.get("Content-Length") or 0))

            do_GET = do_POST = do_PUT = do_PATCH = do_DELETE = _pass_on

        self._server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self._server.daemon_threads = True
        self.url = f"http://127.0.0.1:{self._server.server_port}"
        threading.Thread(target=self._server.serve_forever, daemon=True).start()
        return self

    async def __aexit__(self, *_exc):
        self._server.shutdown()
        self._server.server_close()
