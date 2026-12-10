"""Dual-stack (IPv4 + IPv6) local HTTP server for UVM 1.2 Documentation."""

import errno
import gzip
import http.server
import os
import socket
import socketserver
import sys

COMPRESSIBLE_TYPES = {
    "text/html",
    "text/css",
    "text/plain",
    "text/javascript",
    "application/javascript",
    "application/x-javascript",
    "application/json",
    "application/manifest+json",
    "image/svg+xml",
}

STATIC_CACHE_EXTS = {
    ".js", ".css", ".svg", ".png", ".gif", ".jpg", ".jpeg", ".webp",
    ".woff", ".woff2", ".ttf", ".ico", ".webmanifest", ".json",
}


class OptimizedHTTPRequestHandler(http.server.SimpleHTTPRequestHandler):
    """Serves static files with gzip compression and Cache-Control headers."""

    extensions_map = {
        **http.server.SimpleHTTPRequestHandler.extensions_map,
        ".js": "application/javascript; charset=utf-8",
        ".css": "text/css; charset=utf-8",
        ".html": "text/html; charset=utf-8",
        ".svg": "image/svg+xml",
        ".webmanifest": "application/manifest+json; charset=utf-8",
    }

    def end_headers(self):
        path = self.path.split("?", 1)[0].split("#", 1)[0]
        _, ext = os.path.splitext(path.lower())
        if ext in STATIC_CACHE_EXTS:
            self.send_header("Cache-Control", "public, max-age=3600")
        elif ext in ("", ".html"):
            self.send_header("Cache-Control", "no-cache")
        super().end_headers()

    def send_head(self):
        path = self.translate_path(self.path)
        if os.path.isdir(path):
            return super().send_head()

        ctype = self.guess_type(path)
        base_type = ctype.split(";", 1)[0].strip().lower()
        accept_enc = self.headers.get("Accept-Encoding", "")
        if "gzip" not in accept_enc or base_type not in COMPRESSIBLE_TYPES:
            return super().send_head()

        try:
            with open(path, "rb") as f:
                raw = f.read()
            fs = os.stat(path)
        except OSError:
            return super().send_head()

        if len(raw) < 512:
            return super().send_head()

        compressed = gzip.compress(raw, compresslevel=6)
        self.send_response(200)
        self.send_header("Content-type", ctype)
        self.send_header("Content-Encoding", "gzip")
        self.send_header("Vary", "Accept-Encoding")
        self.send_header("Content-Length", str(len(compressed)))
        self.send_header("Last-Modified", self.date_time_string(fs.st_mtime))
        self.end_headers()
        self._gzip_payload = compressed
        return None

    def do_GET(self):
        self._gzip_payload = None
        f = self.send_head()
        if self._gzip_payload is not None:
            self.wfile.write(self._gzip_payload)
            self._gzip_payload = None
        elif f:
            try:
                self.copyfile(f, self.wfile)
            finally:
                f.close()


class DualStackHTTPServer(socketserver.ThreadingMixIn, http.server.HTTPServer):
    address_family = socket.AF_INET6
    daemon_threads = True
    allow_reuse_address = False

    def server_bind(self):
        self.socket.setsockopt(socket.IPPROTO_IPV6, socket.IPV6_V6ONLY, 0)
        super().server_bind()


class IPv4HTTPServer(socketserver.ThreadingMixIn, http.server.HTTPServer):
    address_family = socket.AF_INET
    daemon_threads = True
    allow_reuse_address = False


def main():
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 8000
    handler = OptimizedHTTPRequestHandler
    try:
        with DualStackHTTPServer(("::", port), handler) as httpd:
            print(f"Serving HTTP on :: (IPv4 + IPv6) port {port} (gzip + cache enabled) ...", flush=True)
            httpd.serve_forever()
    except OSError as exc:
        if exc.errno in (errno.EAFNOSUPPORT, errno.EPROTONOSUPPORT):
            # Fallback to IPv4-only if IPv6 is disabled on the host
            with IPv4HTTPServer(("0.0.0.0", port), handler) as httpd:
                print(f"Serving HTTP on 0.0.0.0 port {port} (gzip + cache enabled) ...", flush=True)
                httpd.serve_forever()
        else:
            print(f"[ERROR] Cannot start server on port {port}: {exc}", file=sys.stderr, flush=True)
            sys.exit(1)


if __name__ == "__main__":
    main()
