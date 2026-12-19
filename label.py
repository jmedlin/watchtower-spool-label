#!/usr/bin/env python3
"""Generic labels for the Brother QL-820NWB: ask the printer what is loaded, render to fit, print.

The printer address comes from PRINTER_URI (tcp://<ip>:9100) or PRINTER_HOST in .env.

  label.py media                               # what roll is loaded (JSON)
  label.py render --out /tmp/lbl [content...]  # writes /tmp/lbl.png (print data) + /tmp/lbl-preview.png
  label.py print /tmp/lbl.png [--copies N]     # re-checks the roll, then prints exactly that image

Content (repeatable, kept in the order given):
  --title TEXT   big bold        --bold TEXT   bold
  --line TEXT    regular         --small TEXT  small regular
  --qr DATA      QR code beside (or above) the text
  --image PATH   print a picture/logo instead of (or with) text
Layout: --align center|left, --no-wrap, --length MM (continuous rolls only),
        --label ID (skip the printer query, e.g. 62x29, 29x90, 62), --border.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import socket
import subprocess
import sys
import time
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont, ImageOps

import wtconfig

HERE = Path(__file__).resolve().parent
MODEL = wtconfig.printer_model()
DPI = 300
MM = DPI / 25.4

# ---------------------------------------------------------------- printer query
def _status_raw(host: str, port: int, timeout: float = 6.0) -> bytes:
    """Send invalidate + init + ESC i S and read the 32-byte status block."""
    last = None
    for attempt in range(4):  # printer may refuse the first connect while waking
        try:
            with socket.create_connection((host, port), timeout=timeout) as s:
                s.settimeout(timeout)
                s.sendall(b"\x00" * 200 + b"\x1b\x40" + b"\x1b\x69\x53")
                buf = b""
                end = time.time() + timeout
                while len(buf) < 32 and time.time() < end:
                    try:
                        chunk = s.recv(64)
                    except socket.timeout:
                        break
                    if not chunk:
                        break
                    buf += chunk
                i = buf.find(b"\x80\x20\x42")
                if i >= 0 and len(buf) - i >= 32:
                    return buf[i:i + 32]
                last = f"short/odd reply ({len(buf)} bytes): {buf.hex()}"
        except OSError as e:
            last = str(e)
        time.sleep(2)
    raise OSError(f"no status from {host}:{port}: {last}")


def _snmp_media(host: str):
    """Printer-MIB prtInputMediaName via net-snmp CLI (built into macOS). Returns (w, l, die_cut, name) or None."""
    exe = shutil.which("snmpget") or "/usr/bin/snmpget"
    if not os.path.exists(exe):
        return None
    try:
        r = subprocess.run([exe, "-v1", "-c", "public", "-t", "3", "-r", "2", "-Oqv", host,
                            "1.3.6.1.2.1.43.8.2.1.12.1.1"], capture_output=True, text=True, timeout=20)
    except Exception:
        return None
    name = r.stdout.strip().strip('"').replace('\\"', '"')
    m = re.search(r"(\d+)\s*mm\s*x\s*(\d+)\s*mm", name)
    if m:
        return int(m.group(1)), int(m.group(2)), True, name
    m = re.search(r"(\d+)\s*mm", name)
    if m:
        return int(m.group(1)), 0, False, name
    return None


def match_label(width_mm: int, length_mm: int, die_cut: bool, red: bool = False):
    from brother_ql.labels import ALL_LABELS, FormFactor
    for lab in ALL_LABELS:
        if lab.restricted_to_models and MODEL not in lab.restricted_to_models:
            continue
        if lab.form_factor == FormFactor.PTOUCH_ENDLESS:
            continue
        w, l = lab.tape_size
        if not die_cut:
            if lab.form_factor == FormFactor.ENDLESS and w == width_mm and l == 0:
                if lab.identifier.endswith("red") == red:
                    return lab
            continue
        if lab.form_factor in (FormFactor.DIE_CUT, FormFactor.ROUND_DIE_CUT) and w == width_mm and l == length_mm:
            return lab
    # tolerate 1 mm reporting differences (e.g. 38 vs 39)
    for lab in ALL_LABELS:
        if lab.restricted_to_models and MODEL not in lab.restricted_to_models:
            continue
        w, l = lab.tape_size
        if die_cut and l and abs(w - width_mm) <= 1 and abs(l - length_mm) <= 1:
            return lab
    return None


def label_info(lab) -> dict:
    from brother_ql.labels import FormFactor
    ff = {FormFactor.DIE_CUT: "die-cut", FormFactor.ENDLESS: "continuous",
          FormFactor.ROUND_DIE_CUT: "round die-cut"}.get(lab.form_factor, str(lab.form_factor))
    return {"label": lab.identifier, "name": lab.name, "form": ff,
            "width_mm": lab.tape_size[0], "length_mm": lab.tape_size[1],
            "printable_dots": list(lab.dots_printable), "red": lab.identifier.endswith("red")}


def query_media(host=None, port=None) -> dict:
    """SNMP first (the QL-820NWB answers it reliably); raw ESC i S status as fallback."""
    if host is None:
        host, port = wtconfig.printer_host_port()
    snmp = _snmp_media(host)
    errors, model = [], None
    if snmp:
        width, length, die_cut, source = snmp[0], snmp[1], snmp[2], f"snmp: {snmp[3]}"
        red = False
    else:
        raw = _status_raw(host, port)
        width, mtype, length = raw[10], raw[11], raw[17]
        try:
            from brother_ql.reader import interpret_response
            st = interpret_response(raw)
            errors, model = st.get("errors", []), st.get("model")
        except Exception:
            pass
        if width == 0 or mtype == 0:
            raise SystemExit(json.dumps({"error": "no media loaded (or cover open)", "errors": errors}))
        die_cut = mtype in (0x0B, 0x4B) or length > 0
        red = (not die_cut) and width == 62 and raw[12] >= 2
        source = "status"
    lab = match_label(width, length, die_cut, red)
    info = {"reported": {"width_mm": width, "length_mm": length, "die_cut": die_cut,
                         "source": source, "errors": errors, "model": model}}
    if lab is None:
        info["error"] = (f"loaded media {width}x{length}mm ({'die-cut' if die_cut else 'continuous'}) "
                         "is not a known QL label")
        return info
    info.update(label_info(lab))
    return info


def get_label(identifier: str):
    from brother_ql.labels import ALL_LABELS
    for lab in ALL_LABELS:
        if lab.identifier == identifier:
            return lab
    raise SystemExit(f"error: unknown label id {identifier!r}")

# ---------------------------------------------------------------- fonts
_STYLE_NAMES = {"bold": ["Bold"], "regular": ["Regular"], "italic": ["Oblique", "Italic"]}
_FALLBACK = {
    "bold": ["/System/Library/Fonts/Supplemental/Arial Bold.ttf",
             "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
             "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf"],
    "regular": ["/System/Library/Fonts/Supplemental/Arial.ttf",
                "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
                "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf"],
}
_font_src: dict = {}


def _font_source(style):
    if style in _font_src:
        return _font_src[style]
    helv = "/System/Library/Fonts/Helvetica.ttc"
    if os.path.exists(helv):
        for idx in range(12):
            try:
                f = ImageFont.truetype(helv, 20, index=idx)
            except OSError:
                break
            fam, sub = f.getname()
            if fam == "Helvetica" and sub in _STYLE_NAMES[style]:
                _font_src[style] = (helv, idx)
                return _font_src[style]
    for p in _FALLBACK.get(style, _FALLBACK["regular"]):
        if os.path.exists(p):
            _font_src[style] = (p, 0)
            return _font_src[style]
    raise SystemExit(f"error: no font for {style}")


def font(style, size):
    p, i = _font_source(style)
    return ImageFont.truetype(p, max(6, int(size)), index=i)


def tw(f, s):
    l, _, r, _ = f.getbbox(s)
    return r - l

# ---------------------------------------------------------------- layout
STYLE = {"title": ("bold", 1.45), "bold": ("bold", 1.0), "line": ("regular", 1.0), "small": ("regular", 0.62)}


def wrap(f, text, width, allow):
    if tw(f, text) <= width or not allow:
        return [text]
    words, lines, cur = text.split(), [], ""
    for w in words:
        t = (cur + " " + w).strip()
        if tw(f, t) <= width or not cur:
            cur = t
        else:
            lines.append(cur)
            cur = w
    lines.append(cur)
    return lines


MAX_BASE = 600
TEXT_SIZE = None


def layout_text(items, box_w, box_h, allow_wrap):
    """Largest base size where every item fits box_w (wrapping words) and the stack fits box_h."""
    def attempt(base):
        out, total = [], 0
        for kind, text in items:
            style, k = STYLE[kind]
            size = base * k
            f = font(style, size)
            for ln in wrap(f, text, box_w, allow_wrap):
                if tw(f, ln) > box_w:
                    return None
                lh = size * 1.15
                out.append((style, size, ln, lh))
                total += lh
        if out and total - (out[-1][3] - out[-1][1]) > box_h:
            return None
        return out, total
    lo, hi, best = 6, MAX_BASE, None
    while lo <= hi:
        mid = (lo + hi) // 2
        r = attempt(mid)
        if r:
            best, lo = r, mid + 1
        else:
            hi = mid - 1
    return best


def qr_img(data, side):
    import qrcode
    best = None
    for ecc in (qrcode.constants.ERROR_CORRECT_M, qrcode.constants.ERROR_CORRECT_L):
        q = qrcode.QRCode(error_correction=ecc, box_size=1, border=0)
        q.add_data(data)
        q.make(fit=True)
        im = q.make_image(fill_color="black", back_color="white").convert("L")
        n = im.size[0]
        s = max(1, side // n)
        im = im.resize((n * s, n * s), Image.NEAREST)
        if best is None or im.size[0] > best.size[0] * 1.1:
            best = im
    return best


def compose(W, H, items, qr, image, align, allow_wrap, margin, border):
    """Draw content on a W x H landscape canvas (reading direction = W)."""
    img = Image.new("L", (W, H), 255)
    d = ImageDraw.Draw(img)
    x0, y0, x1, y1 = margin, margin, W - margin, H - margin
    if border:
        d.rounded_rectangle((2, 2, W - 3, H - 3), radius=int(2 * MM), outline=0, width=4)
        x0, y0, x1, y1 = x0 + 8, y0 + 8, x1 - 8, y1 - 8
    side_items = [x for x in (("qr", qr) if qr else None, ("image", image) if image else None) if x]
    if side_items and not items and len(side_items) == 1:
        kind, val = side_items[0]
        g = qr_img(val, min(x1 - x0, y1 - y0)) if kind == "qr" else _fit_image(val, x1 - x0, y1 - y0)
        img.paste(g, ((W - g.size[0]) // 2, (H - g.size[1]) // 2))
        return img
    # graphics go at the right side (or top if the box is tall)
    tall = (y1 - y0) > (x1 - x0) * 1.3
    for kind, val in side_items:
        if tall:
            avail = min(x1 - x0, int((y1 - y0) * 0.55))
            g = qr_img(val, avail) if kind == "qr" else _fit_image(val, x1 - x0, avail)
            img.paste(g, (x0 + (x1 - x0 - g.size[0]) // 2, y0))
            y0 += g.size[1] + 12
        else:
            avail = y1 - y0
            g = qr_img(val, avail) if kind == "qr" else _fit_image(val, int((x1 - x0) * 0.45), avail)
            img.paste(g, (x1 - g.size[0], y0 + (avail - g.size[1]) // 2))
            x1 -= g.size[0] + 14
    if items:
        res = layout_text(items, x1 - x0, y1 - y0, allow_wrap)
        if allow_wrap:
            flat = layout_text(items, x1 - x0, y1 - y0, False)
            # only wrap when it makes the text clearly bigger
            if flat and (not res or flat[0][0][1] * 1.3 >= res[0][0][1]):
                res = flat
        if not res:
            raise SystemExit("error: text does not fit this label even at the smallest size")
        lines, total = res
        global TEXT_SIZE
        TEXT_SIZE = round(lines[0][1] / STYLE[items[0][0]][1])
        total -= lines[-1][3] - lines[-1][1]
        y = y0 + ((y1 - y0) - total) / 2
        for style, size, ln, lh in lines:
            f = font(style, size)
            asc, desc = f.getmetrics()
            x = x0 if align == "left" else x0 + ((x1 - x0) - tw(f, ln)) / 2 - f.getbbox(ln)[0]
            d.text((x, y + size * 0.82), ln, font=f, fill=0, anchor="ls")
            y += lh
    return img


def _fit_image(path, w, h):
    im = Image.open(path)
    im = ImageOps.exif_transpose(im)
    if im.mode in ("RGBA", "LA", "P"):
        im = im.convert("RGBA")
        bg = Image.new("RGBA", im.size, (255, 255, 255, 255))
        im = Image.alpha_composite(bg, im)
    im = im.convert("L")
    im.thumbnail((w, h), Image.LANCZOS)
    return im.point(lambda p: 0 if p < 140 else 255)


def text_length_needed(items, H, qr, allow_wrap):
    """For continuous rolls: label length (dots) that lets text fill the tape height."""
    fake_w = 20000
    res = layout_text(items, fake_w, H - 24, False) if items else None
    w = 0
    if res:
        for style, size, ln, lh in res[0]:
            w = max(w, tw(font(style, size), ln))
    if qr:
        w += H + 14
    return w + 2 * int(3 * MM)


def render(lab, items, qr, image, align, allow_wrap, length_mm, border):
    from brother_ql.labels import FormFactor
    pw, ph = lab.dots_printable  # pw = across the tape, ph = along the feed (0 = continuous)
    margin = int(1.0 * MM)
    if lab.form_factor == FormFactor.ENDLESS:
        across = pw
        if lab.tape_size[0] >= 50:
            # wide tape: text reads across the tape, like a die-cut label of the chosen length
            along = int((length_mm or 29) * MM)
            return compose(across, along, items, qr, image, align, allow_wrap, margin, border)
        # narrow tape: text reads along the tape; length grows to fit unless given
        if length_mm:
            along = int(length_mm * MM)
        else:
            along = max(int(20 * MM), min(int(150 * MM), text_length_needed(items, across, qr, allow_wrap)))
        canvas = compose(along, across, items, qr, image, align, allow_wrap, margin, border)
        return canvas.rotate(90, expand=True)  # -> pw wide
    if lab.form_factor == FormFactor.ROUND_DIE_CUT:
        margin = int(pw * 0.15)
    landscape_w, landscape_h = max(pw, ph), min(pw, ph)
    canvas = compose(landscape_w, landscape_h, items, qr, image, align, allow_wrap, margin, border)
    if pw < ph:
        canvas = canvas.rotate(90, expand=True)
    return canvas


def preview_of(img: Image.Image, lab) -> Image.Image:
    """The label on a grey background at true proportions, upright for reading."""
    from brother_ql.labels import FormFactor
    im = img.convert("RGB")
    if im.size[0] < im.size[1]:
        im = im.rotate(-90, expand=True)
    pad = 40
    bg = Image.new("RGB", (im.size[0] + 2 * pad, im.size[1] + 2 * pad), (200, 200, 205))
    mask = Image.new("L", im.size, 0)
    md = ImageDraw.Draw(mask)
    if lab.form_factor == FormFactor.ROUND_DIE_CUT:
        md.ellipse((0, 0, im.size[0] - 1, im.size[1] - 1), fill=255)
    else:
        md.rounded_rectangle((0, 0, im.size[0] - 1, im.size[1] - 1), radius=int(2.5 * MM), fill=255)
    bg.paste(im, (pad, pad), mask)
    return bg

# ---------------------------------------------------------------- print
def send(img: Image.Image, lab, copies: int, host=None, port=None):
    if host is None:
        host, port = wtconfig.printer_host_port()
    from brother_ql.conversion import convert
    from brother_ql.raster import BrotherQLRaster
    from brother_ql.backends.helpers import send as ql_send
    qlr = BrotherQLRaster(MODEL)
    qlr.exception_on_warning = True
    data = convert(qlr=qlr, images=[img.convert("RGB")] * copies, label=lab.identifier, rotate="0",
                   threshold=50.0, dither=False, compress=True, red=False, dpi_600=False, hq=True, cut=True)
    res = ql_send(instructions=data, printer_identifier=f"tcp://{host}:{port}",
                  backend_identifier="network", blocking=True)
    if res.get("printer_state") and res["printer_state"].get("errors"):
        raise SystemExit(f"error: printer reported {res['printer_state']['errors']}")

# ---------------------------------------------------------------- cli
class Item(argparse.Action):
    def __call__(self, parser, ns, values, option_string=None):
        ns.items = (getattr(ns, "items", None) or []) + [(self.dest, values)]


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("media", help="ask the printer what roll is loaded (JSON)")

    r = sub.add_parser("render", help="render a label to fit the loaded roll")
    r.add_argument("--out", required=True, help="output path without extension")
    for k in ("title", "bold", "line", "small"):
        r.add_argument(f"--{k}", dest=k, action=Item, metavar="TEXT")
    r.add_argument("--qr")
    r.add_argument("--image")
    r.add_argument("--align", choices=["center", "left"], default="center")
    r.add_argument("--no-wrap", action="store_true")
    r.add_argument("--length", type=float, help="label length in mm (continuous rolls)")
    r.add_argument("--border", action="store_true")
    r.add_argument("--label", help="skip the printer query and use this label id")
    r.add_argument("--max-size", type=int, help="cap the text size (the text_size another render reported) so a set of labels matches")

    pr = sub.add_parser("print", help="print a rendered label PNG")
    pr.add_argument("png")
    pr.add_argument("--copies", type=int, default=1)
    pr.add_argument("--label", help="skip the media check and use this label id")

    a = p.parse_args(argv)

    if a.cmd == "media":
        info = query_media()
        print(json.dumps(info, indent=2))
        return 0 if "label" in info else 3

    if a.cmd == "render":
        if a.label:
            lab = get_label(a.label)
        else:
            info = query_media()
            if "label" not in info:
                print(json.dumps(info, indent=2)); return 3
            lab = get_label(info["label"])
        items = getattr(a, "items", None) or []
        if not (items or a.qr or a.image):
            raise SystemExit("error: nothing to print (give --title/--line/--qr/--image)")
        global MAX_BASE
        if a.max_size:
            MAX_BASE = a.max_size
        img = render(lab, items, a.qr, a.image, a.align, not a.no_wrap, a.length, a.border)
        img = img.point(lambda v: 0 if v < 128 else 255).convert("1")
        out = Path(a.out)
        out.parent.mkdir(parents=True, exist_ok=True)
        png, prev = out.with_suffix(".png"), out.parent / (out.name + "-preview.png")
        img.save(png, pnginfo=_meta(lab.identifier))
        preview_of(img, lab).save(prev)
        print(json.dumps({"label": lab.identifier, "name": lab.name, "png": str(png),
                          "preview": str(prev), "size_dots": list(img.size),
                          "text_size": TEXT_SIZE}, indent=2))
        return 0

    if a.cmd == "print":
        img = Image.open(a.png)
        rendered_for = img.info.get("ql_label")
        if a.label:
            lab = get_label(a.label)
        else:
            info = query_media()
            if "label" not in info:
                print(json.dumps(info, indent=2)); return 3
            lab = get_label(info["label"])
            if rendered_for and rendered_for != lab.identifier:
                raise SystemExit(f"error: image was rendered for {rendered_for} but {lab.identifier} is "
                                 "loaded now; render again")
        send(img.convert("1"), lab, max(1, a.copies))
        print(f"printed {a.copies} x {lab.name} on {wtconfig.printer_host_port()[0]}")
        return 0


def _meta(label_id):
    from PIL.PngImagePlugin import PngInfo
    m = PngInfo()
    m.add_text("ql_label", label_id)
    return m


if __name__ == "__main__":
    sys.exit(main())
