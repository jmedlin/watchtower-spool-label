---
name: watchtower-spool-label
description: Add a filament spool to Watchtower from a photo and print its QR label on a Brother QL-820NWB (62x29 mm labels), or reprint the label for an existing Watchtower spool ID. Use when the user says a spool is new or opened and sends a spool photo, starts a spool batch, or asks to reprint a spool label.
---

# Spool photo to Watchtower label

The user sends: "new" or "opened", a photo of the spool (or its box/label), and for an
opened spool the total weight in grams (filament + spool).

All commands run in the folder where the user cloned this repository (called
`$WT_DIR` below; replace it with the real path, e.g. `~/watchtower-spool-label`),
on a computer that can reach both the Watchtower server and the label printer
(a coding agent such as Claude Code or Codex running on that computer, possibly
driven from a phone, e.g. with Claude Remote Control). `.env` there holds the
Watchtower URL, API key and printer address; never print or echo the API key.
Watchtower is the inventory: spools are created and read there.

## Reprint a label
If the user asks to reprint a label for a spool ID (e.g. "reprint 42"), do not
identify, look anything up or create anything. Run:
```
cd $WT_DIR
.venv/bin/python reprint_label.py 42
```
It reads the spool from Watchtower and prints **1 copy** by default (`--copies N` if
they ask for more; `--dry-run` renders without printing). Reply with one line: the
spool id and what it is (brand, material, color). On a 404, tell them that id isn't
in Watchtower; don't guess another id. Reprints don't interrupt an open batch.

## Batch mode
The user may start a batch, e.g. "batch: all new, location Shelf A" or "opened batch,
location Dry Box 2". Remember the status (new/opened) and location and apply them to
every following photo without asking again, until they say the batch is done, start
a new batch, or override one photo ("this one is opened, 640 g"). In an opened batch
they still give each spool's total weight with its photo. Handle each photo fully
(create + print) before the next, and keep each reply to one or two lines
("#42 Polymaker PolyLite PLA Galaxy Black, 2 labels"). When the batch ends, send a
short summary list of the spool ids created and anything estimated or failed.

## 1. Check the inputs
- New or opened not stated: ask. Opened without a total weight: ask for it.
- Photo unreadable (brand, material or color unclear): ask for a clearer photo of
  the side label rather than guessing.

## 2. Identify the filament from the photo
Read: manufacturer, material (PLA, PETG, ABS, ASA, TPU, PLA-CF...), product line
(Basic, Matte, Silk, Pro, HF...), color name exactly as the maker names it, net
weight (usually 1 kg), diameter (assume 1.75 unless shown). Look hard for the SKU on
the photo (often labelled "SKU:" near the barcode); ignore Amazon FNSKU codes
starting with X00.

## 3. Look up details on the manufacturer's site
Search the web for the product page (`<brand> <product line> <material> <color>`).
Take from the maker's page, not a reseller, where possible:
- color hex: from the maker's product data or swatch if given; otherwise from
  SpoolmanDB when it has that exact brand, line and color:
  `.venv/bin/python spool_tare.py --manufacturer "<brand>" --material <mat> --color "<color>"`
  (prints color_hex; Panchroma is listed under Polymaker). Only if neither has it,
  estimate from the image and say so.
- density (g/cm3), net weight, diameter
- Store to use per brand (an example table; edit it for the stores you buy from):

  | Brand | Store |
  |---|---|
  | Ambrosia (West3D house brand) | https://west3d.com |
  | Polymaker, Panchroma | https://shop.polymaker.com |
  | Prusament | https://www.prusa3d.com |
  | anything else | the maker's own store |

  Use that store's product page as the listing link when it has one. On Shopify
  stores (such as West3D and Polymaker), `<product url>.json` lists every variant
  with its title, sku and price; fetch it with curl's default user agent (a browser
  user agent may get HTTP 429).
- Price: if the store lists a price for that exact variant (1 kg, with spool, the
  right color, matching SKU), pass it with `--cost` (regular listed price, no tax or
  shipping). If there's no price or no exact variant match, leave cost out and say so.
- SKU: if it wasn't on the photo, take it from the product listing (variant/color
  selector, product details or the JSON above). Pass it with `--sku`.
- The product listing URL (the maker's page for that exact product/color if it
  exists). Always put it at the end of `--notes`, e.g. "Nozzle 190-230C, bed 50-60C.
  Listing: https://...". If no listing was found, write "Listing: not found".
- print temps for notes, as "Nozzle 190-230C, bed 50-60C" (optional)

For **every** spool (new or opened), set the empty spool weight (tare):
1. The weight printed on the spool, box or listing if shown (e.g. "Spool weight: ~145g").
2. Otherwise **SpoolmanDB** (https://github.com/Donkie/SpoolmanDB, used only as a
   data source):
   `.venv/bin/python spool_tare.py --manufacturer "<brand>" [--material PLA] [--name "<product line>"] [--weight 1000]`
   prints spool_weight and spool_type. It downloads the database on first use and
   caches it (`--refresh` re-downloads). Pick the row matching the spool type in the
   photo (cardboard vs plastic).
3. Otherwise https://theemptyspool.cc/ (brand page:
   `https://theemptyspool.cc/brand/<brand-slug>`). Pick the entry that matches the
   spool size and type (cardboard vs plastic, v1 vs v2) visible in the photo.
If several fit, use the closest match and say which one you used. If no source has
the brand, ask the user for the tare weight (or to weigh an empty spool).

Keep going without asking when a field is just missing; leave it out. Tell the user
which values were estimates.

## 4. Create the spool in Watchtower
```
cd $WT_DIR
.venv/bin/python create_spool.py --material PLA --color "Black" \
  --manufacturer "Panchroma" --variant "Matte" --color-hex "#1A1A1A" \
  --diameter 1.75 --density 1.24 --initial-weight 1000 --tare-weight 145 \
  --sku CA04001 --cost 19.99 --status sealed --location "Shelf A" \
  --notes "Nozzle 190-230C, bed 50-60C. Listing: https://shop.polymaker.com/products/..."
```
- Location: pass `--location` with the batch's location, or a location the user gives
  for a single spool. Without one, `DEFAULT_LOCATION` from `.env` is used if set.
- New spool: `--status sealed --initial-weight <net g> --tare-weight <empty g>`
  (no remaining weight). Never leave tare out; if no source has it, ask the user.
- Opened spool: `--status available --initial-weight <net g> --tare-weight <empty g>
  --remaining-weight <total - empty>`. If the result is below 0 or above the net
  weight, stop and check the numbers with the user.
- Duplicate boxes of the same product each get their own spool, reusing the first
  one's looked-up fields.
- Run with `--dry-run` first if anything looks uncertain; it prints the request only.
- Output is JSON: take `spool_ids[0]` as the spool id. Non-zero exit = failure; show
  the user the stderr message ("missing configuration" = fill in `.env`; 401/403 =
  the API key is wrong or lacks the submit scope / filament.write; "Could not reach"
  = Watchtower isn't reachable from this computer).
- Never retry a create that might have succeeded; that makes a duplicate spool.
  Check Watchtower or ask the user first.

## 5. Print the label
```
.venv/bin/python print_label.py --spool-id <id> --manufacturer "Panchroma" \
  --material PLA --variant "Matte" --color "Black" --copies 2
```
- Copies: **2 for a new spool** (one on the box, one inside it for when the spool is
  opened), **1 for an opened spool**.
- Use the same manufacturer, material and color strings sent to Watchtower; they are
  encoded in the QR (`<WATCHTOWER_URL>/?spool=<id>&m=..&c=..&mf=..`).
- `--preview out.png` writes the label image (send it if the user asks to see it);
  `--dry-run` renders without printing.
- If printing fails, the spool already exists: say so, give the id, and re-run only
  the print command once the printer is fixed. The printer may refuse the first
  connect while waking from sleep; print_label.py retries.

## 6. Reply
One short message: spool id, the main fields (brand, line, material, color, hex,
remaining grams for opened), which values were estimated, and how many labels printed.
