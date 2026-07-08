#!/usr/bin/env python3
"""Serve dist/ locally for testing the static MCP registry.

Maps extensionless API paths (e.g. /v0.1/servers) to <path>/index.json and
serves everything as application/json. Query strings (limit, cursor, search,
version) are ignored, matching static-host behavior. %2F in server names is
NOT decoded before path matching (it stays a literal directory name on disk).

Usage: python3 scripts/dev-server.py [port]   (default 8080)
"""
import http.server
import os
import sys
from pathlib import Path

DIST = Path(__file__).resolve().parent.parent / "dist"


class Handler(http.server.SimpleHTTPRequestHandler):
    def translate_path(self, path):
        # Strip query string; keep %2F literal (do NOT unquote the path).
        rel = path.split("?", 1)[0].lstrip("/")
        if ".." in rel.split("/"):
            return str(DIST / "404")
        p = DIST / rel if rel else DIST
        if p.is_dir():
            p = p / "index.json"
        return str(p)

    def guess_type(self, path):
        return "application/json" if str(path).endswith(".json") else super().guess_type(path)

    def end_headers(self):
        # Allow browser-based tools (e.g. registry UIs) to read this registry.
        self.send_header("Access-Control-Allow-Origin", "*")
        super().end_headers()


def main():
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 8080
    if not DIST.is_dir():
        sys.exit("dist/ not found; run scripts/build.py first")
    os.chdir(DIST)
    print(f"Serving {DIST} at http://127.0.0.1:{port} (try /v0.1/servers)")
    http.server.ThreadingHTTPServer(("127.0.0.1", port), Handler).serve_forever()


if __name__ == "__main__":
    main()
