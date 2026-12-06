#!/usr/bin/env python3
"""Render a 62x29mm Watchtower spool label and print it on a Brother QL printer.

Layout:
  left column : Manufacturer (bold), Material, Product line (italic), Color (bold, up to 2 lines)
  middle-right: QR code, full label height
  far right   : Watchtower spool ID, rotated to read bottom-to-top

Usage:
  .venv/bin/python print_label.py --spool-id 42 --manufacturer "Panchroma" \
      --material PLA --variant "Matte" --color "Black" --copies 2 [--preview out.png] [--dry-run]
"""
from __future__ import annotations

import argparse
import glob
import os
import sys
from pathlib import Path
from urllib.parse import quote, urlencode

import qrcode
from PIL import Image, ImageDraw, ImageFont

HERE = Path(__file__).resolve().parent

# 62x29 die-cut on QL-820NWB at 300 dpi: printable area is 696 x 271 dots.
W, H = 696, 271
MARGIN = 6          # inner padding (dots, ~0.5 mm)
TEXT_RIGHT = 340    # left text column may extend to here at most
QR_GAP = 10         # gap between text column and QR
ID_COL_W = 62       # width reserved for the rotated ID at the far right


def load_env() -> None:
    try:
        from dotenv import load_dotenv
        load_dotenv(HERE / ".env")
    except ImportError:
        pass


# ---------- fonts ----------
FONT_CANDIDATES = {
    # (macOS Helvetica collection, wanted style name)
    "bold": ["Bold"],
    "regular": ["Regular"],
    "italic": ["Oblique", "Italic"],
}
FALLBACK_FILES = {
    "bold": ["/System/Library/Fonts/Supplemental/Arial Bold.ttf",
             "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
             "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"],
    "regular": ["/System/Library/Fonts/Supplemental/Arial.ttf",
                "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf",
                "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"],
    "italic": ["/System/Library/Fonts/Supplemental/Arial Italic.ttf",
               "/usr/share/fonts/truetype/liberation/LiberationSans-Italic.ttf",
               "/usr/share/fonts/truetype/dejavu/DejaVuSans-Oblique.ttf"],
}
_font_cache: dict = {}


def _find_font_source(style: str):
    """Return (path, index) for a Helvetica face on macOS, else an Arial/Liberation file."""
    if style in _font_cache:
        return _font_cache[style]
    helv = "/System/Library/Fonts/Helvetica.ttc"
    if os.path.exists(helv):
        for idx in range(12):
            try:
                f = ImageFont.truetype(helv, 20, index=idx)
            except OSError:
                break
            family, sub = f.getname()
            if family == "Helvetica" and sub in FONT_CANDIDATES[style]:
                _font_cache[style] = (helv, idx)
                return _font_cache[style]
    for p in FALLBACK_FILES[style]:
        if os.path.exists(p):
            _font_cache[style] = (p, 0)
            return _font_cache[style]
    raise SystemExit(f"error: no font found for style {style!r}")


def font(style: str, size: int) -> ImageFont.FreeTypeFont:
    path, idx = _find_font_source(style)
    return ImageFont.truetype(path, size, index=idx)


def text_w(f, s: str) -> int:
    l, _, r, _ = f.getbbox(s)
    return r - l


def fit_size(style: str, s: str, max_w: int, start: int, min_size: int = 14) -> int:
    size = start
    while size > min_size and text_w(font(style, size), s) > max_w:
        size -= 1
    return size


def wrap_two_lines(style: str, s: str, max_w: int, size: int) -> list[str]:
    """Split s into at most 2 lines that fit max_w at the given size (best balanced split)."""
    f = font(style, size)
    if text_w(f, s) <= max_w:
        return [s]
    words = s.split()
    best = None
    for i in range(1, len(words)):
        a, b = " ".join(words[:i]), " ".join(words[i:])
        widest = max(text_w(f, a), text_w(f, b))
        if best is None or widest < best[0]:
            best = (widest, [a, b])
    return best[1] if best else [s]


# ---------- QR ----------
def qr_url(base: str, spool_id: str, material: str, color: str, manufacturer: str) -> str:
    q = urlencode({"spool": spool_id, "m": material, "c": color, "mf": manufacturer}, quote_via=quote)
    return f"{base.rstrip('/')}/?{q}"


def qr_image(data: str, size: int) -> Image.Image:
    """QR at an integer module size (crisp edges), as close to `size` as possible.

    No quiet-zone border is drawn: the label's unprintable top/bottom margins and the
    white gaps beside the QR provide it. Uses ECC M, dropping to L if that fills
    the height noticeably better.
    """
    best = None
    for ecc in (qrcode.constants.ERROR_CORRECT_M, qrcode.constants.ERROR_CORRECT_L):
        qr = qrcode.QRCode(error_correction=ecc, box_size=1, border=0)
        qr.add_data(data)
        qr.make(fit=True)
        img = qr.make_image(fill_color="black", back_color="white").convert("1")
        n = img.size[0]
        scale = max(1, size // n)
        out = img.resize((n * scale, n * scale), Image.NEAREST)
        if best is None or out.size[0] > best.size[0] * 1.1:
            best = out
    return best


# ---------- render ----------
def render(spool_id: str, manufacturer: str, material: str, variant: str | None,
           color: str, base_url: str) -> Image.Image:
    img = Image.new("L", (W, H), 255)
    d = ImageDraw.Draw(img)

    # Right side: rotated ID at the far right edge
    id_size = fit_size("bold", spool_id, H - 2 * MARGIN, 52, 18)
    fid = font("bold", id_size)
    l, t, r, b = fid.getbbox(spool_id)
    tw, th = r - l, b - t
    tmp = Image.new("L", (tw + 4, th + 4), 255)
    ImageDraw.Draw(tmp).text((2 - l, 2 - t), spool_id, font=fid, fill=0)
    rot = tmp.rotate(90, expand=True)  # reads bottom-to-top, as on the sample
    id_x = W - MARGIN - rot.size[0]
    img.paste(rot, (id_x, (H - rot.size[1]) // 2))

    # QR: full height, right-aligned against the ID column
    url = qr_url(base_url, spool_id, material, color, manufacturer)
    q = qr_image(url, H)
    qx = min(id_x - 10, W - ID_COL_W) - q.size[0]
    qx = max(qx, TEXT_RIGHT + QR_GAP)
    img.paste(q.convert("L"), (qx, (H - q.size[1]) // 2))

    # Left column text
    col_w = min(TEXT_RIGHT, qx - QR_GAP) - MARGIN
    lines = []  # (style, text, size)
    lines.append(("bold", manufacturer, fit_size("bold", manufacturer, col_w, 50)))
    lines.append(("regular", material, fit_size("regular", material, col_w, 40)))
    if variant:
        lines.append(("italic", variant, fit_size("italic", variant, col_w, 40)))
    c_size = 50
    c_lines = wrap_two_lines("bold", color, col_w, c_size)
    while c_size > 14 and any(text_w(font("bold", c_size), s) > col_w for s in c_lines):
        c_size -= 1
        c_lines = wrap_two_lines("bold", color, col_w, c_size)
    for s in c_lines:
        lines.append(("bold", s, c_size))

    # Shrink everything together if the stack is taller than the label
    def stack_h(ls, k=1.0):
        return sum(int(sz * k * 1.12) for _, _, sz in ls)
    k = 1.0
    while stack_h(lines, k) > H - 2 * MARGIN and k > 0.5:
        k -= 0.02
    lines = [(st, s, max(12, int(sz * k))) for st, s, sz in lines]

    total = stack_h(lines)
    y = (H - total) // 2
    for st, s, sz in lines:
        f = font(st, sz)
        asc, _ = f.getmetrics()
        lh = int(sz * 1.12)
        # baseline-anchored so mixed sizes line up evenly
        d.text((MARGIN, y + (lh - sz) // 2 + int(sz * 0.9)), s, font=f, fill=0, anchor="ls")
        y += lh

    return img.point(lambda p: 0 if p < 128 else 255).convert("1")


# ---------- print ----------
def build_instructions(img: Image.Image, copies: int, model: str, label: str) -> bytes:
    from brother_ql.conversion import convert
    from brother_ql.raster import BrotherQLRaster
    qlr = BrotherQLRaster(model)
    qlr.exception_on_warning = True
    return convert(qlr=qlr, images=[img.convert("RGB")] * copies, label=label,
                   rotate="0", threshold=50.0, dither=False, compress=True,
                   red=False, dpi_600=False, hq=True, cut=True)


def wait_for_printer(uri: str, attempts: int = 4, timeout: float = 8.0) -> None:
    """The QL-820NWB sleeps when idle and may refuse the first connect; retry until it answers."""
    import socket
    import time
    host, _, port = uri[len("tcp://"):].partition(":")
    last = None
    for i in range(attempts):
        try:
            with socket.create_connection((host, int(port or 9100)), timeout=timeout):
                return
        except OSError as e:
            last = e
            time.sleep(2)
    raise OSError(f"printer did not answer after {attempts} tries: {last}")


def send(data: bytes, uri: str) -> None:
    from brother_ql.backends.helpers import send as ql_send
    if uri.startswith("tcp://"):
        wait_for_printer(uri)
    backend = "network" if uri.startswith("tcp://") else None
    res = ql_send(instructions=data, printer_identifier=uri, backend_identifier=backend, blocking=True)
    # network backend can't read status reliably; only fail on explicit errors
    if res.get("printer_state") and res["printer_state"].get("errors"):
        raise SystemExit(f"error: printer reported {res['printer_state']['errors']}")


def main(argv=None) -> int:
    load_env()
    p = argparse.ArgumentParser(description="Render and print a Watchtower spool label (62x29mm).")
    p.add_argument("--spool-id", required=True, help="Watchtower spool ID (printed sideways, goes in the QR)")
    p.add_argument("--manufacturer", required=True)
    p.add_argument("--material", required=True, help="e.g. PLA, PETG, PCTG")
    p.add_argument("--variant", default="", help="product line, shown in italics (optional)")
    p.add_argument("--color", required=True)
    p.add_argument("--copies", type=int, default=1, choices=[1, 2, 3, 4])
    p.add_argument("--preview", help="write the rendered label to this PNG path")
    p.add_argument("--dry-run", action="store_true", help="render and build printer data, but don't send")
    p.add_argument("--base-url", default=os.getenv("WATCHTOWER_URL"),
                   help="Watchtower URL encoded in the QR (default: WATCHTOWER_URL from .env)")
    p.add_argument("--printer", default=os.getenv("PRINTER_URI"),
                   help="e.g. tcp://<printer-ip>:9100 or usb://0x04f9:0x209d (default: PRINTER_URI from .env)")
    p.add_argument("--model", default=os.getenv("PRINTER_MODEL", "QL-820NWB"))
    p.add_argument("--label", default=os.getenv("LABEL_SIZE", "62x29"))
    a = p.parse_args(argv)
    if not a.base_url:
        p.error("set WATCHTOWER_URL in .env (or pass --base-url)")
    if not a.printer and not a.dry_run:
        p.error("set PRINTER_URI in .env (or pass --printer)")

    img = render(str(a.spool_id), a.manufacturer, a.material, a.variant or None, a.color, a.base_url)
    if a.preview:
        img.save(a.preview)
        print(f"preview: {a.preview}")
    print("qr:", qr_url(a.base_url, str(a.spool_id), a.material, a.color, a.manufacturer))

    data = build_instructions(img, a.copies, a.model, a.label)
    if a.dry_run:
        print(f"dry run: {a.copies} label(s), {len(data)} bytes ready for {a.printer or '<no PRINTER_URI set>'} (not sent)")
        return 0
    try:
        send(data, a.printer)
    except SystemExit:
        raise
    except Exception as e:  # network errors etc.
        print(f"error: could not print to {a.printer}: {e}", file=sys.stderr)
        return 2
    print(f"printed {a.copies} label(s) on {a.printer}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
