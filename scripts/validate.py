#!/usr/bin/env python3
"""Validate servers/*.json against the vendored server.json schema plus registry policy.

Policy checks (always enforced):
  - name matches <NAMESPACE>/<name> (reverse-DNS namespace; see NAMESPACE below)
  - no duplicate names across files
  - version present and non-empty
  - no secret values embedded (headers/env vars with isSecret must not carry a value;
    values must not look like credentials)

Schema validation requires the `jsonschema` package; if it is missing, a reduced
structural check runs instead and a warning is printed (CI always installs jsonschema).

Exit code 0 = all valid, 1 = validation failure.
"""
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SERVERS_DIR = ROOT / "servers"
SCHEMA_PATH = ROOT / "schemas" / "server.schema.json"

# Change this to your organization's reverse-DNS namespace (e.g. "com.acme").
NAMESPACE = "com.example"
NAME_RE = re.compile(rf"^{re.escape(NAMESPACE)}/[a-z0-9]([a-z0-9._-]*[a-z0-9])?$")
SECRET_VALUE_RE = re.compile(
    r"(ghp_|gho_|github_pat_|xox[baprs]-|sk-[A-Za-z0-9]|AKIA[0-9A-Z]{16}|Bearer\s+\S{8,})"
)


def fail(errors):
    for e in errors:
        print(f"ERROR: {e}", file=sys.stderr)
    sys.exit(1)


def check_secrets(doc, path, errors):
    """Recursively find KeyValueInput-like objects and flag embedded secrets."""
    if isinstance(doc, dict):
        if "isSecret" in doc and doc.get("isSecret") and doc.get("value"):
            errors.append(f"{path}: input '{doc.get('name', '?')}' is marked isSecret but has a literal value")
        for v in doc.values():
            if isinstance(v, str) and SECRET_VALUE_RE.search(v):
                errors.append(f"{path}: value looks like an embedded credential: {v[:20]}...")
            check_secrets(v, path, errors)
    elif isinstance(doc, list):
        for item in doc:
            check_secrets(item, path, errors)


def structural_check(doc, path, errors):
    for field in ("name", "description", "version"):
        if not isinstance(doc.get(field), str) or not doc[field].strip():
            errors.append(f"{path}: missing or empty required field '{field}'")
    if not doc.get("remotes") and not doc.get("packages"):
        errors.append(f"{path}: must define at least one of 'remotes' or 'packages'")


def main():
    schema = json.loads(SCHEMA_PATH.read_text())
    try:
        import jsonschema
        validator = jsonschema.Draft7Validator(schema)
    except ImportError:
        validator = None
        print("WARNING: jsonschema not installed; running reduced structural checks only", file=sys.stderr)

    files = sorted(SERVERS_DIR.glob("*.json"))
    if not files:
        fail(["no server definitions found in servers/"])

    errors, seen_names = [], {}
    for f in files:
        rel = f.relative_to(ROOT)
        try:
            doc = json.loads(f.read_text())
        except json.JSONDecodeError as e:
            errors.append(f"{rel}: invalid JSON: {e}")
            continue

        structural_check(doc, rel, errors)
        if validator:
            for err in validator.iter_errors(doc):
                loc = "/".join(str(p) for p in err.absolute_path) or "<root>"
                errors.append(f"{rel}: schema violation at {loc}: {err.message}")

        name = doc.get("name", "")
        if name and not NAME_RE.match(name):
            errors.append(f"{rel}: name '{name}' does not match required pattern {NAMESPACE}/<name>")
        if name in seen_names:
            errors.append(f"{rel}: duplicate server name '{name}' (also in {seen_names[name]})")
        elif name:
            seen_names[name] = rel

        check_secrets(doc, rel, errors)

    if errors:
        fail(errors)
    print(f"OK: {len(files)} server definition(s) valid")


if __name__ == "__main__":
    main()
