#!/usr/bin/env python3
"""
Vault — Local Development Server

A small dev server tailored to this project. Replaces `python -m http.server`
with three things the built-in version doesn't give you:

  1. Correct MIME types for ES modules (.js, .mjs) — without this, some
     browsers refuse to execute imports.
  2. No-cache headers so edits are picked up on refresh without ctrl+shift+R.
  3. Optional security-header injection (--headers) so you can verify the
     production CSP, X-Frame-Options, etc. locally before pushing to Vercel.

Usage
-----
    python serve.py                  # port 3000, no-cache, no security headers
    python serve.py --port 8000      # custom port
    python serve.py --headers        # inject production security headers
    python serve.py --quiet          # suppress request logs
    python serve.py --host 0.0.0.0   # expose on the local network (testing only)
"""

import argparse
import http.server
import os
import socketserver
import sys
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).parent.resolve()

# Browsers are picky about ES module MIME types. The stdlib server gets some of
# these wrong (or omits them), so we patch the lookup table.
EXTRA_MIME = {
    ".js":          "application/javascript; charset=utf-8",
    ".mjs":         "application/javascript; charset=utf-8",
    ".css":         "text/css; charset=utf-8",
    ".json":        "application/json; charset=utf-8",
    ".html":        "text/html; charset=utf-8",
    ".svg":         "image/svg+xml",
    ".ico":         "image/x-icon",
    ".webmanifest": "application/manifest+json",
    ".woff":        "font/woff",
    ".woff2":       "font/woff2",
}

# Production-grade response headers. Mirrored from what vercel.json should ship.
# Use --headers to test them locally before deploying.
SECURITY_HEADERS = {
    "Content-Security-Policy": (
        "default-src 'self'; "
        "script-src 'self'; "
        "style-src 'self' 'unsafe-inline'; "
        "img-src 'self' data:; "
        "connect-src 'self'; "
        "frame-ancestors 'none'; "
        "base-uri 'self'; "
        "form-action 'self'"
    ),
    "X-Frame-Options":         "DENY",
    "X-Content-Type-Options":  "nosniff",
    "Referrer-Policy":         "no-referrer",
    "Permissions-Policy":      "camera=(), microphone=(), geolocation=()",
}


# ── Console color helpers ──────────────────────────────────

# Older Windows consoles need a nudge before ANSI escape codes work.
if sys.platform == "win32":
    os.system("")

_USE_COLOR = sys.stdout.isatty() and not os.environ.get("NO_COLOR")


def _color(code: str, text: str) -> str:
    return f"\033[{code}m{text}\033[0m" if _USE_COLOR else text


# ── Request handler ────────────────────────────────────────

class VaultRequestHandler(http.server.SimpleHTTPRequestHandler):
    """Static file handler with MIME fixes, no-cache, and optional security headers."""

    inject_headers = False
    quiet          = False

    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=str(ROOT), **kwargs)

    def guess_type(self, path):
        ext = Path(path).suffix.lower()
        if ext in EXTRA_MIME:
            return EXTRA_MIME[ext]
        return super().guess_type(path)

    def end_headers(self):
        # Always disable caching in dev — otherwise refreshes show stale code.
        self.send_header("Cache-Control", "no-store, no-cache, must-revalidate, max-age=0")
        self.send_header("Pragma",        "no-cache")
        self.send_header("Expires",       "0")
        if self.inject_headers:
            for name, value in SECURITY_HEADERS.items():
                self.send_header(name, value)
        super().end_headers()

    def log_message(self, fmt, *args):
        if self.quiet:
            return
        ts      = datetime.now().strftime("%H:%M:%S")
        request = args[0] if args                else ""
        status  = args[1] if len(args) > 1       else "?"
        s       = str(status)
        col     = "32" if s.startswith("2") else "33" if s.startswith("3") else "31"
        print(f"  {_color('90', ts)}  {_color(col, s)}  {request}")


# ── Entrypoint ─────────────────────────────────────────────

def main():
    parser = argparse.ArgumentParser(
        description="Vault local development server",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="Run `python serve.py --headers` to test the production CSP locally.",
    )
    parser.add_argument("--port",    "-p", type=int, default=3000, help="port to bind (default: 3000)")
    parser.add_argument("--host",          default="127.0.0.1",   help="host to bind (default: 127.0.0.1)")
    parser.add_argument("--headers",       action="store_true",   help="inject production security headers")
    parser.add_argument("--quiet",   "-q", action="store_true",   help="suppress request logs")
    args = parser.parse_args()

    VaultRequestHandler.inject_headers = args.headers
    VaultRequestHandler.quiet          = args.quiet

    print()
    print(_color("1;36", "  Vault dev server"))
    print(f"  serving:  {ROOT}")
    print(f"  url:      http://{args.host}:{args.port}/")
    if args.headers:
        print(f"  headers:  {_color('33', 'security headers ON')} (CSP, X-Frame-Options, etc.)")
    print(f"  cache:    disabled (edits picked up on refresh)")
    print(_color("90", "  press Ctrl+C to stop"))
    print()

    socketserver.TCPServer.allow_reuse_address = True
    try:
        with socketserver.TCPServer((args.host, args.port), VaultRequestHandler) as httpd:
            httpd.serve_forever()
    except KeyboardInterrupt:
        print()
        print(_color("90", "  stopped."))
        sys.exit(0)
    except OSError as e:
        # macOS=48, Linux=98, Windows=10048. Across all three: address in use.
        if e.errno in (48, 98, 10048):
            msg = f"  ✗ Port {args.port} already in use. Try --port {args.port + 1}"
            print(_color("31", msg), file=sys.stderr)
            sys.exit(1)
        raise


if __name__ == "__main__":
    main()
