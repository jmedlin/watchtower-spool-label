#!/usr/bin/env python3
"""Create a spool in Watchtower and print the new spool id(s) as JSON.

Reads WATCHTOWER_URL and WATCHTOWER_API_KEY from a .env file next to the
project root (or the environment). Standard library only.

Usage:
  create_spool.py --material PLA --color "Black" [--manufacturer Panchroma] \
      [--variant Matte] [--color-hex "#000000"] [--status sealed|available] \
      [--initial-weight 1000] [--remaining-weight 812] [--tare-weight 196] \
      [--diameter 1.75] [--density 1.24] [--sku ...] [--notes ...] [--dry-run]

Output (stdout): {"spool_ids": [123], "request": {...}}
"""
import argparse
import json
import os
import sys
import urllib.error
import urllib.request
from pathlib import Path


def load_env():
    here = Path(__file__).resolve().parent
    for p in (here / ".env", here.parent / ".env"):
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
    ap.add_argument("--material", required=True, help="material_type, e.g. PLA, PETG")
    ap.add_argument("--color", required=True, help="color name, e.g. Black")
    ap.add_argument("--manufacturer")
    ap.add_argument("--variant", help="product line, e.g. Matte, Silk, Basic")
    ap.add_argument("--color-hex", help="#RRGGBB")
    ap.add_argument("--status", choices=["sealed", "available"])
    ap.add_argument("--initial-weight", type=float, help="net filament grams when full")
    ap.add_argument("--remaining-weight", type=float, help="net filament grams now")
    ap.add_argument("--tare-weight", type=float, help="empty spool grams")
    ap.add_argument("--diameter", type=float, choices=[1.75, 2.85])
    ap.add_argument("--density", type=float)
    ap.add_argument("--sku")
    ap.add_argument("--cost", type=float)
    ap.add_argument("--location")
    ap.add_argument("--notes")
    ap.add_argument("--purchase-date", help="YYYY-MM-DD")
    ap.add_argument("--dry-run", action="store_true", help="print the request, send nothing")
    a = ap.parse_args()

    body = {"material_type": a.material, "color": a.color}
    for key, val in [
        ("manufacturer", a.manufacturer), ("variant", a.variant),
        ("color_hex", a.color_hex), ("status", a.status),
        ("initial_weight", a.initial_weight), ("remaining_weight", a.remaining_weight),
        ("tare_weight", a.tare_weight), ("diameter", a.diameter),
        ("density", a.density), ("sku", a.sku), ("cost", a.cost),
        ("location", a.location), ("notes", a.notes),
        ("purchase_date", a.purchase_date),
    ]:
        if val is not None and val != "":
            body[key] = val

    if a.dry_run:
        print(json.dumps({"spool_ids": [], "request": body, "dry_run": True}, indent=2))
        return 0

    load_env()
    base = os.environ.get("WATCHTOWER_URL", "").rstrip("/")
    if not base:
        print("WATCHTOWER_URL is missing; put it in the .env file", file=sys.stderr)
        return 2
    key = os.environ.get("WATCHTOWER_API_KEY", "")
    if not key or key.startswith("paste"):
        print("WATCHTOWER_API_KEY is missing; put it in the .env file", file=sys.stderr)
        return 2

    req = urllib.request.Request(
        f"{base}/api/public/v1/spools",
        data=json.dumps(body).encode(),
        method="POST",
        headers={
            "Authorization": f"Bearer {key}",
            "Content-Type": "application/json",
            "Accept": "application/json",
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            resp = json.loads(r.read().decode() or "{}")
    except urllib.error.HTTPError as e:
        detail = e.read().decode(errors="replace")
        print(f"Watchtower returned HTTP {e.code}: {detail}", file=sys.stderr)
        return 1
    except urllib.error.URLError as e:
        print(f"Could not reach {base} (check your network/VPN): {e.reason}", file=sys.stderr)
        return 1

    if not resp.get("success"):
        print(f"Watchtower error: {json.dumps(resp)}", file=sys.stderr)
        return 1
    ids = (resp.get("data") or {}).get("spool_ids") or []
    print(json.dumps({"spool_ids": ids, "request": body}, indent=2))
    return 0 if ids else 1


if __name__ == "__main__":
    sys.exit(main())
