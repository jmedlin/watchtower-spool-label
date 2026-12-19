#!/usr/bin/env python3
"""Read-only queries over the Watchtower spool inventory. Never writes.

Fetches GET /api/public/v1/spools once (returns every spool) and filters locally.

Examples:
  query_spools.py --material PLA --color white
  query_spools.py --material TPU --group-by manufacturer,variant,material,color
  query_spools.py --brand ambrosia --material ASA --totals
  query_spools.py --brand polymaker --material PLA --totals        # Polymaker + Panchroma
  query_spools.py --color orange --material PCTG --open
  query_spools.py --open-dupes                                    # >1 open spool of a type
  query_spools.py --id 42
  query_spools.py --text "quadra teal"
  query_spools.py --summary manufacturer,material                 # grams per group
Add --json for machine output, --snapshot FILE to read a saved response instead.
"""
import argparse
import colorsys
import json
import re
import sys
import urllib.error
import urllib.request
from collections import defaultdict
from pathlib import Path

import wtconfig

HERE = Path(__file__).resolve().parent

# Brands treated as one group when filtering by brand.
BRAND_GROUPS = [
    {"polymaker", "panchroma"},
    {"ambrosia", "west3d", "west 3d"},
    {"bambu", "bambu lab", "bambulab"},
    {"prusa", "prusament"},
]

FIELD_ALIASES = {"material": "material_type", "brand": "manufacturer", "maker": "manufacturer",
                 "line": "variant", "product_line": "variant"}




def fetch(snapshot=None):
    if snapshot:
        resp = json.loads(Path(snapshot).read_text())
    else:
        base, key = wtconfig.watchtower()
        req = urllib.request.Request(f"{base}/spools",
                                     headers={"Authorization": f"Bearer {key}", "Accept": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=30) as r:
                resp = json.loads(r.read().decode() or "{}")
        except urllib.error.HTTPError as e:
            sys.exit(f"Watchtower returned HTTP {e.code}: {e.read().decode(errors='replace')[:300]}")
        except urllib.error.URLError as e:
            sys.exit(f"Could not reach {base} (check the URL and your network/VPN): {e.reason}")
    data = resp.get("data", resp)
    return data.get("spools", data if isinstance(data, list) else [])


def norm(s):
    return re.sub(r"\s+", " ", str(s or "").strip().lower())


def brand_set(q):
    q = norm(q)
    for g in BRAND_GROUPS:
        if any(q == b or q in b or b in q for b in g):
            return g
    return {q}


def brand_match(spool, q):
    m = norm(spool.get("manufacturer"))
    return any(b in m for b in brand_set(q))


def material_match(spool, q):
    """'PLA' matches PLA, PLA+, PLA-CF, Silk PLA; not PCTG. Exact with a trailing '='."""
    m = norm(spool.get("material_type"))
    q = norm(q)
    if q.endswith("="):
        return m == q[:-1]
    return re.search(r"(^|[^a-z])" + re.escape(q) + r"($|[^a-z])", m) is not None


def hex_family(h):
    h = str(h or "").lstrip("#")
    if not re.fullmatch(r"[0-9a-fA-F]{6}", h):
        return None
    r, g, b = (int(h[i:i + 2], 16) / 255 for i in (0, 2, 4))
    hue, light, sat = colorsys.rgb_to_hls(r, g, b)
    hue *= 360
    if light >= 0.88 or (light >= 0.75 and sat < 0.25):
        return "white"
    if light <= 0.12:
        return "black"
    if sat < 0.15:
        return "grey"
    if (hue < 45 and light < 0.35) or (20 <= hue < 45 and sat < 0.45):
        return "brown"
    if hue < 12 or hue >= 345:
        return "pink" if light > 0.7 else "red"
    if hue < 40:
        return "orange"
    if hue < 68:
        return "yellow"
    if hue < 160:
        return "green"
    if hue < 195:
        return "teal"
    if hue < 255:
        return "blue"
    if hue < 290:
        return "purple"
    return "pink"


COLOR_SYNONYMS = {"gray": "grey", "silver": "grey", "cyan": "teal", "turquoise": "teal", "aqua": "teal",
                  "violet": "purple", "magenta": "pink", "gold": "yellow", "tan": "brown", "beige": "brown",
                  "ivory": "white", "natural": "white", "clear": "transparent"}


def color_match(spool, q):
    """Returns 'name' (word in the colour name), 'hex' (swatch falls in that colour family) or None."""
    name = norm(spool.get("color"))
    q = norm(q)
    if q and q in name:
        return "name"
    fam = COLOR_SYNONYMS.get(q, q)
    if fam != q and fam in name:
        return "name"
    if fam == hex_family(spool.get("color_hex")):
        return "hex"
    return None


def is_open(s):
    return norm(s.get("status")) != "sealed"


def grams(s):
    v = s.get("remaining_weight")
    if v is None:
        v = s.get("initial_weight") or 0
    try:
        return float(v)
    except (TypeError, ValueError):
        return 0.0


def type_key(s, fields=("manufacturer", "variant", "material_type", "color")):
    return tuple(str(s.get(f) or "").strip() for f in fields)


def label(s):
    parts = [s.get("manufacturer"), s.get("variant"), s.get("material_type"), s.get("color")]
    return " ".join(str(p) for p in parts if p)


def row(s):
    return {"id": s.get("id"), "type": label(s), "hex": s.get("color_hex"), "status": s.get("status"),
            "remaining_g": round(grams(s)), "pct": s.get("percentage_remaining"),
            "location": s.get("location"), "sku": s.get("sku"),
            **({"match": s["_match"]} if s.get("_match") else {})}


def fields_arg(text):
    return tuple(FIELD_ALIASES.get(f.strip(), f.strip()) for f in text.split(",") if f.strip())


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--id", type=int, nargs="+")
    ap.add_argument("--brand", action="append", help="repeatable; Polymaker and Panchroma are one group")
    ap.add_argument("--material", action="append", help="repeatable; PLA also matches PLA+, PLA-CF; 'PLA=' exact")
    ap.add_argument("--color", action="append", help="repeatable; name word or colour family from hex")
    ap.add_argument("--variant")
    ap.add_argument("--location")
    ap.add_argument("--text", help="substring across brand, line, material, colour, sku, notes, location")
    st = ap.add_mutually_exclusive_group()
    st.add_argument("--open", action="store_true", help="opened spools only (status not sealed)")
    st.add_argument("--sealed", action="store_true")
    ap.add_argument("--include-empty", action="store_true", help="include spools with 0 g left")
    ap.add_argument("--totals", action="store_true", help="add total grams / counts")
    ap.add_argument("--summary", metavar="FIELDS", help="group and total, e.g. manufacturer,material")
    ap.add_argument("--group-by", metavar="FIELDS", help="list distinct types, e.g. variant,material,color")
    ap.add_argument("--open-dupes", nargs="?", const="manufacturer,variant,material,color", metavar="FIELDS",
                    help="types with more than one open spool (default key brand,line,material,colour)")
    ap.add_argument("--locations", action="store_true", help="list locations with counts")
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--snapshot")
    a = ap.parse_args()

    spools = fetch(a.snapshot)
    out = []
    for s in spools:
        if a.id and s.get("id") not in a.id:
            continue
        if not a.include_empty and not a.id and grams(s) <= 0:
            continue
        if a.brand and not any(brand_match(s, b) for b in a.brand):
            continue
        if a.material and not any(material_match(s, m) for m in a.material):
            continue
        if a.color:
            hits = [color_match(s, c) for c in a.color]
            hit = "name" if "name" in hits else ("hex" if "hex" in hits else None)
            if not hit:
                continue
            s["_match"] = "colour name" if hit == "name" else f"swatch {s.get('color_hex')} looks {hex_family(s.get('color_hex'))}"
        if a.variant and norm(a.variant) not in norm(s.get("variant")):
            continue
        if a.location and norm(a.location) not in norm(s.get("location")):
            continue
        if a.text:
            hay = " ".join(norm(s.get(f)) for f in ("manufacturer", "variant", "material_type", "color", "sku", "notes", "location"))
            if not all(w in hay for w in norm(a.text).split()):
                continue
        if a.open and not is_open(s):
            continue
        if a.sealed and is_open(s):
            continue
        out.append(s)
    out.sort(key=lambda s: (type_key(s), s.get("id") or 0))

    result = {"total_spools_in_inventory": len(spools), "matched": len(out)}

    if a.open_dupes:
        key = fields_arg(a.open_dupes)
        groups = defaultdict(list)
        for s in out:
            if is_open(s):
                groups[type_key(s, key)].append(s)
        result["open_dupes"] = [{"type": " ".join(p for p in k if p), "open_spools": [row(s) for s in v],
                                 "open_grams": round(sum(grams(s) for s in v))}
                                for k, v in sorted(groups.items()) if len(v) > 1]
    elif a.summary or a.group_by:
        key = fields_arg(a.summary or a.group_by)
        groups = defaultdict(list)
        for s in out:
            groups[type_key(s, key)].append(s)
        result["groups"] = [{"group": " / ".join(p or "-" for p in k), "spools": len(v),
                             "open": sum(is_open(s) for s in v), "sealed": sum(not is_open(s) for s in v),
                             "grams": round(sum(grams(s) for s in v)), "ids": [s.get("id") for s in v]}
                            for k, v in sorted(groups.items(), key=lambda kv: -sum(grams(s) for s in kv[1]))]
    elif a.locations:
        groups = defaultdict(list)
        for s in out:
            groups[s.get("location") or "(none)"].append(s)
        result["locations"] = {k: {"spools": len(v), "grams": round(sum(grams(s) for s in v))} for k, v in sorted(groups.items())}
    else:
        result["spools"] = [row(s) for s in out]

    if a.totals or a.summary:
        result["totals"] = {"spools": len(out), "grams": round(sum(grams(s) for s in out)),
                            "open_spools": sum(is_open(s) for s in out),
                            "open_grams": round(sum(grams(s) for s in out if is_open(s))),
                            "sealed_spools": sum(not is_open(s) for s in out),
                            "sealed_grams": round(sum(grams(s) for s in out if not is_open(s)))}

    if a.json:
        print(json.dumps(result, indent=1))
        return
    print(f"{result['matched']} of {result['total_spools_in_inventory']} spools matched")
    for r in result.get("spools", []):
        extra = f"  [{r['match']}]" if r.get("match") else ""
        print(f"#{r['id']:<4} {r['type']:<48} {r['hex'] or '':8} {r['status'] or '':9} {r['remaining_g']:>5} g  {r['location'] or ''}{extra}")
    for g in result.get("groups", []):
        print(f"{g['group']:<55} {g['spools']:>2} spools ({g['open']} open, {g['sealed']} sealed) {g['grams']:>6} g  ids {g['ids']}")
    for d in result.get("open_dupes", []):
        print(f"{d['type']}: {len(d['open_spools'])} open, {d['open_grams']} g")
        for r in d["open_spools"]:
            print(f"   #{r['id']} {r['remaining_g']} g  {r['location'] or ''}")
    for k, v in result.get("locations", {}).items():
        print(f"{k:<25} {v['spools']:>3} spools {v['grams']:>7} g")
    if "totals" in result:
        t = result["totals"]
        print(f"TOTAL {t['spools']} spools, {t['grams']} g  (open {t['open_spools']} / {t['open_grams']} g, sealed {t['sealed_spools']} / {t['sealed_grams']} g)")


if __name__ == "__main__":
    main()
