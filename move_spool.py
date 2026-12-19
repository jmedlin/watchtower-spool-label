#!/usr/bin/env python3
"""Move one or more Watchtower spools to a location. Changes ONLY the location field.

Usage:
  move_spool.py 42 43 --to "Shelf A" [--dry-run]
  move_spool.py 44 --to "Dry Box 2" --new-location      # allow a location not used yet
Reads GET /spools first (checks ids exist, shows current location), then sends
PATCH /spools/{id} {"location": ...} for each spool not already there.
"""
import argparse
import json
import sys
import urllib.error
import urllib.request
from pathlib import Path

import wtconfig

HERE = Path(__file__).resolve().parent




def call(method, url, key, body=None):
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(url, data=data, method=method, headers={
        "Authorization": f"Bearer {key}", "Accept": "application/json",
        **({"Content-Type": "application/json"} if data else {})})
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.loads(r.read().decode() or "{}")


def label(s):
    return " ".join(str(s.get(f)) for f in ("manufacturer", "variant", "material_type", "color") if s.get(f))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("ids", type=int, nargs="+")
    ap.add_argument("--to", required=True, help="target location name")
    ap.add_argument("--new-location", action="store_true", help="allow a location no spool uses yet")
    ap.add_argument("--dry-run", action="store_true", help="show what would change, send nothing")
    a = ap.parse_args()

    base, key = wtconfig.watchtower()
    try:
        spools = call("GET", f"{base}/spools", key)["data"]["spools"]
    except urllib.error.HTTPError as e:
        sys.exit(f"Watchtower returned HTTP {e.code}: {e.read().decode(errors='replace')[:300]}")
    except urllib.error.URLError as e:
        sys.exit(f"Could not reach Watchtower (check the URL and your network/VPN): {e.reason}")

    by_id = {s["id"]: s for s in spools}
    known = sorted({s.get("location") for s in spools if s.get("location")})
    target = a.to.strip()
    # Reuse the existing spelling when only case/spacing differs.
    for loc in known:
        if loc.lower() == target.lower():
            target = loc
            break
    else:
        if not a.new_location:
            sys.exit(f'"{target}" is not a location in use yet. Existing: {", ".join(known) or "(none yet)"}. '
                     f"Re-run with --new-location if it is meant to be new.")

    missing = [i for i in a.ids if i not in by_id]
    if missing:
        sys.exit(f"No spool with id {', '.join(map(str, missing))}; nothing changed.")

    results = []
    for i in a.ids:
        s = by_id[i]
        old = s.get("location")
        r = {"id": i, "spool": label(s), "from": old, "to": target}
        if old == target:
            r["result"] = "already there"
        elif a.dry_run:
            r["result"] = "dry run, not sent"
        else:
            try:
                got = call("PATCH", f"{base}/spools/{i}", key, {"location": target})
                r["result"] = "moved" if got.get("data", {}).get("location", target) == target else f"unexpected: {got}"
            except urllib.error.HTTPError as e:
                r["result"] = f"HTTP {e.code}: {e.read().decode(errors='replace')[:200]}"
        results.append(r)
        print(f"#{i} {r['spool']}: {old or '(none)'} -> {target}  [{r['result']}]")
    print(json.dumps(results))
    if any(not r["result"] in ("moved", "already there", "dry run, not sent") for r in results):
        sys.exit(1)


if __name__ == "__main__":
    main()
