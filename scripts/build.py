#!/usr/bin/env python3
"""Compile servers/*.json into static MCP Registry API responses under dist/.

Model 1 (current-version-only): each source file carries exactly one version;
history lives in git. Emits, per the MCP Registry API (2025-12-01):

  dist/v0.1/servers/index.json                                   -> GET /v0.1/servers
  dist/v0.1/servers/<urlencoded-name>/versions/index.json        -> GET .../versions
  dist/v0.1/servers/<urlencoded-name>/versions/<ver>/index.json  -> GET .../versions/<ver>
  dist/v0.1/servers/<urlencoded-name>/versions/latest/index.json -> GET .../versions/latest

publishedAt/updatedAt derive from git history (first/last commit touching the
file) so output is deterministic across rebuilds. Uncommitted files fall back
to the Unix epoch and print a warning.

Run scripts/validate.py first (build also refuses to run on invalid input).
"""
import json
import shutil
import subprocess
import sys
import urllib.parse
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SERVERS_DIR = ROOT / "servers"
DIST = ROOT / "dist"
API_VERSION = "v0.1"
EPOCH = "1970-01-01T00:00:00Z"
META_KEY = "io.modelcontextprotocol.registry/official"


def git_dates(path):
    """Return (publishedAt, updatedAt) ISO timestamps from git history of `path`."""

    def log(*args):
        out = subprocess.run(
            ["git", "log", "--format=%aI", *args, "--", str(path)],
            cwd=ROOT, capture_output=True, text=True,
        ).stdout.strip().splitlines()
        return out

    first = log("--diff-filter=A", "--follow")
    last = log("-1")
    if not first or not last:
        print(f"WARNING: {path.name} has no git history; using epoch timestamps", file=sys.stderr)
        return EPOCH, EPOCH
    return first[-1], last[0]


def server_response(doc, published_at, updated_at):
    return {
        "server": doc,
        "_meta": {
            META_KEY: {
                "status": "active",
                "publishedAt": published_at,
                "updatedAt": updated_at,
                "isLatest": True,
            }
        },
    }


def write_json(path, payload):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2) + "\n")


def main():
    # Refuse to build invalid input.
    check = subprocess.run([sys.executable, str(ROOT / "scripts" / "validate.py")])
    if check.returncode != 0:
        sys.exit("build aborted: validation failed")

    if DIST.exists():
        shutil.rmtree(DIST)

    entries = []
    for f in sorted(SERVERS_DIR.glob("*.json")):
        doc = json.loads(f.read_text())
        published_at, updated_at = git_dates(f)
        entries.append((doc, server_response(doc, published_at, updated_at)))

    entries.sort(key=lambda e: e[0]["name"])
    base = DIST / API_VERSION / "servers"

    write_json(base / "index.json", {
        "servers": [resp for _, resp in entries],
        "metadata": {"count": len(entries)},
    })

    for doc, resp in entries:
        enc = urllib.parse.quote(doc["name"], safe="")  # com.dell/x -> com.dell%2Fx
        vdir = base / enc / "versions"
        write_json(vdir / "index.json", {"servers": [resp], "metadata": {"count": 1}})
        write_json(vdir / doc["version"] / "index.json", resp)
        write_json(vdir / "latest" / "index.json", resp)

    print(f"OK: built {len(entries)} server(s) into {DIST.relative_to(ROOT)}/")


if __name__ == "__main__":
    main()
