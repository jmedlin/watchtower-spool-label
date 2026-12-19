#!/usr/bin/env python3
"""Look up empty spool weights and color hex codes in SpoolmanDB (data only;
Watchtower stays the inventory).

Usage: spool_tare.py --manufacturer X [--material Y] [--name Z] [--color C]
                     [--weight 1000] [--colors] [--refresh]
Without --colors (and without --color) it groups by spool weight. With --colors or
--color it prints one line per filament with its color_hex / color_hexes.
Downloads SpoolmanDB's filaments.json (https://donkie.github.io/SpoolmanDB/filaments.json)
on first use and caches it in .cache/ in this folder (git-ignored); the cache is
refreshed when older than 30 days, or on --refresh. Matching is case-insensitive
substring. Prints one line per distinct (manufacturer, material, weight, spool_weight,
spool_type) with a count and a few example names.
"""
import argparse
import collections
import json
import sys
import time
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
DB = HERE / ".cache" / "spoolmandb-filaments.json"
URL = "https://donkie.github.io/SpoolmanDB/filaments.json"
MAX_AGE_DAYS = 30


def load_db(refresh: bool):
    stale = not DB.exists() or (time.time() - DB.stat().st_mtime) > MAX_AGE_DAYS * 86400
    if refresh or stale:
        try:
            req = urllib.request.Request(URL, headers={"User-Agent": "watchtower-label-printing-skills"})
            with urllib.request.urlopen(req, timeout=60) as r:
                body = r.read()
            json.loads(body)  # make sure it is valid before caching
            DB.parent.mkdir(exist_ok=True)
            tmp = DB.with_suffix(".tmp")
            tmp.write_bytes(body)
            tmp.replace(DB)
        except Exception as e:
            if not DB.exists():
                sys.exit(f"error: could not download SpoolmanDB from {URL}: {e}")
            print(f"warning: SpoolmanDB refresh failed ({e}); using the cached copy", file=sys.stderr)
    return json.loads(DB.read_text())


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--manufacturer", required=True)
    ap.add_argument("--material")
    ap.add_argument("--name")
    ap.add_argument("--color", help="filter by color/name text, implies --colors")
    ap.add_argument("--colors", action="store_true", help="list each filament with its hex")
    ap.add_argument("--weight", type=float, help="net filament grams, e.g. 1000")
    ap.add_argument("--refresh", action="store_true", help="re-download the database now")
    a = ap.parse_args()

    data = load_db(a.refresh)

    def has(field, needle):
        return needle is None or needle.lower() in str(field or "").lower()

    rows = [x for x in data
            if has(x.get("manufacturer"), a.manufacturer)
            and has(x.get("material"), a.material)
            and has(x.get("name"), a.name)
            and has(x.get("name"), a.color)
            and (a.weight is None or float(x.get("weight") or 0) == a.weight)]
    if not rows:
        makers = sorted({x["manufacturer"] for x in data if has(x.get("manufacturer"), a.manufacturer[:4])})
        print(f"no match. manufacturers like '{a.manufacturer[:4]}': {makers[:20]}", file=sys.stderr)
        return 1

    if a.colors or a.color:
        seen = set()
        print("manufacturer | material | name | color_hex | color_hexes | weight | spool_weight | spool_type")
        for x in sorted(rows, key=lambda x: (x.get("material") or "", x.get("name") or "")):
            hexes = ",".join(x.get("color_hexes") or [])
            key = (x["manufacturer"], x.get("material"), x.get("name"), x.get("color_hex"), hexes)
            if key in seen:
                continue
            seen.add(key)
            hx = f"#{x['color_hex']}" if x.get("color_hex") else ""
            print(f"{x['manufacturer']} | {x.get('material')} | {x.get('name')} | {hx} | {hexes} | "
                  f"{x.get('weight')} | {x.get('spool_weight')} | {x.get('spool_type')}")
        return 0

    groups = collections.defaultdict(list)
    for x in rows:
        key = (x["manufacturer"], x.get("material"), x.get("weight"), x.get("spool_weight"), x.get("spool_type"))
        groups[key].append(x.get("name"))
    print("manufacturer | material | weight | spool_weight | spool_type | count | examples")
    for (m, mat, w, sw, st), names in sorted(groups.items(), key=lambda kv: str(kv[0])):
        print(f"{m} | {mat} | {w} | {sw} | {st} | {len(names)} | {', '.join(names[:3])}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
