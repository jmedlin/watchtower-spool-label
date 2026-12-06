#!/usr/bin/env python3
"""Reprint the label for an existing Watchtower spool. Creates nothing.

Usage: reprint_label.py <spool_id> [--copies 1] [--preview out.png] [--dry-run]
Fetches GET /api/public/v1/spools/<id>, then runs print_label.py with the
spool's manufacturer, material_type, variant and color.
"""
import argparse
import json
import os
import subprocess
import sys
import urllib.error
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent


def load_env():
    for p in (HERE / ".env", HERE.parent / ".env"):
        if p.is_file():
            for line in p.read_text().splitlines():
                line = line.strip()
                if not line or line.startswith("#") or "=" not in line:
                    continue
                k, v = line.split("=", 1)
                os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))
            break


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("spool_id", type=int)
    ap.add_argument("--copies", type=int, default=1)
    ap.add_argument("--preview")
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args()

    load_env()
    base = os.environ.get("WATCHTOWER_URL", "").rstrip("/")
    if not base:
        print("WATCHTOWER_URL is missing; put it in the .env file", file=sys.stderr)
        return 2
    key = os.environ.get("WATCHTOWER_API_KEY", "")
    if not key:
        print("WATCHTOWER_API_KEY is missing; put it in the .env file", file=sys.stderr)
        return 2

    req = urllib.request.Request(
        f"{base}/api/public/v1/spools/{a.spool_id}",
        headers={"Authorization": f"Bearer {key}", "Accept": "application/json"},
    )
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            resp = json.loads(r.read().decode() or "{}")
    except urllib.error.HTTPError as e:
        print(f"Watchtower returned HTTP {e.code}: {e.read().decode(errors='replace')}", file=sys.stderr)
        return 1
    except urllib.error.URLError as e:
        print(f"Could not reach {base} (check your network/VPN): {e.reason}", file=sys.stderr)
        return 1

    data = resp.get("data", resp)
    spool = data.get("spool", data) if isinstance(data, dict) else {}
    material = spool.get("material_type") or spool.get("material")
    color = spool.get("color")
    if not material or not color:
        print(f"Spool {a.spool_id} has no material/color in the response: {json.dumps(resp)[:500]}", file=sys.stderr)
        return 1

    cmd = [sys.executable, str(HERE / "print_label.py"),
           "--spool-id", str(a.spool_id), "--material", str(material),
           "--color", str(color), "--copies", str(a.copies)]
    if spool.get("manufacturer"):
        cmd += ["--manufacturer", str(spool["manufacturer"])]
    if spool.get("variant"):
        cmd += ["--variant", str(spool["variant"])]
    if a.preview:
        cmd += ["--preview", a.preview]
    if a.dry_run:
        cmd += ["--dry-run"]

    print(json.dumps({"spool_id": a.spool_id, "manufacturer": spool.get("manufacturer"),
                      "material": material, "variant": spool.get("variant"),
                      "color": color, "copies": a.copies}))
    return subprocess.call(cmd)


if __name__ == "__main__":
    sys.exit(main())
