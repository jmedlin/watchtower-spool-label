# Watchtower spool labels

Photograph a filament spool, and Claude adds it to your
[Watchtower](https://watchtower3d.com) inventory and prints a QR label for it on a
Brother QL label printer.

This repository has two parts:

- **Command line tools** (Python) that create spools through Watchtower's public API
  and render and print 62 x 29 mm spool labels on a Brother QL printer.
- **A Claude skill** (`skill/watchtower-spool-label/SKILL.md`) that teaches Claude the
  whole workflow: read the spool photo, look up the product on the maker's store,
  find the empty spool weight, create the spool in Watchtower and print the labels.

![Example label](docs/label-example.png)

## How it works

1. You tell Claude whether the spool is **new** (sealed) or **opened**, and send a
   photo of the spool or its box. For an opened spool you also give its total weight
   in grams (filament + spool).
2. Claude reads the brand, material, product line, color, net weight, diameter and
   SKU from the photo.
3. It looks the product up on the manufacturer's store to fill in the color hex,
   density, SKU, price and listing link, and gets the empty spool (tare) weight from
   the spool itself, the listing, or [theemptyspool.cc](https://theemptyspool.cc/).
4. It creates the spool in Watchtower with `create_spool.py`
   (new: status `sealed`; opened: status `available` with remaining weight =
   total weight minus tare).
5. It prints the label with `print_label.py`: **2 copies for a new spool** (one for
   the box, one to keep inside it for when it's opened) and **1 for an opened spool**.

It also supports **batch mode** (set new/opened and a location once for a run of
photos) and **reprints** of a label for any existing spool ID.

## Requirements

- A running **Watchtower** install and an API key for it
  (My Account -> API Keys; the key needs the `submit` scope and the
  `filament.write` permission).
- A **Brother QL** label printer supported by
  [brother_ql](https://github.com/pklaus/brother_ql) (developed on a QL-820NWB),
  loaded with **62 x 29 mm die-cut labels** (DK-1209). Network or USB.
- **Python 3.9+** on a computer that can reach both Watchtower and the printer.
  Developed on macOS; Linux works too (it falls back to Liberation or DejaVu fonts).
- **Claude** with skills support (Claude Code, or the Claude apps) for the photo
  workflow. The scripts also work on their own without Claude.

## Setup

```bash
git clone https://github.com/jmedlin/watchtower-spool-label.git
cd watchtower-spool-label
./setup.sh
```

`setup.sh` creates a `.venv`, installs the dependencies from `requirements.txt`, and
copies `.env.example` to `.env`. Then edit `.env`:

| Key | Example | What it is |
|---|---|---|
| `WATCHTOWER_URL` | `https://watchtower.example.com` | Your Watchtower install. Also the base URL encoded in label QR codes. |
| `WATCHTOWER_API_KEY` | `wt_...` | Watchtower API key (submit scope + filament.write). |
| `PRINTER_URI` | `tcp://192.0.2.10:9100` or `usb://0x04f9:0x209d` | Where the printer is. |
| `PRINTER_MODEL` | `QL-820NWB` | Any model name brother_ql knows. |
| `LABEL_SIZE` | `62x29` | Label size; the layout is designed for 62x29. |

`.env` is in `.gitignore`. Keep it out of version control.

Check everything without printing:

```bash
.venv/bin/python print_label.py --spool-id 42 --manufacturer Panchroma \
    --material PLA --variant Matte --color "Galaxy Black" \
    --preview /tmp/label.png --dry-run
```

## Installing the skill

The skill is `skill/watchtower-spool-label/SKILL.md`. Before installing it, replace
`$WT_DIR` in the file with the folder where you cloned this repository (or leave it
and tell Claude the path), and edit the brand -> store table in step 3 to match
the stores you buy from.

- **Claude Code:** copy the folder to `~/.claude/skills/watchtower-spool-label/`
  (or `.claude/skills/` inside a project).
- **Claude apps (claude.ai, desktop, mobile):** zip the
  `watchtower-spool-label` folder and upload it under Settings -> Capabilities ->
  Skills.

The scripts must run on a computer that can reach your Watchtower server and the
printer. From a phone, that means Claude running on that computer: for example
Claude Code there, driven through a remote session from the Claude mobile app.

## Using it with Claude

| You say | What happens |
|---|---|
| "New spool" + photo | Creates a sealed spool, prints 2 labels. |
| "Opened, 812 g" + photo | Creates an available spool with remaining = 812 minus tare, prints 1 label. |
| "Batch: all new, location Shelf A" then photos | Applies new + location to each photo until you say the batch is done; ends with a summary. |
| "Reprint 42" | Reads spool 42 from Watchtower and prints 1 label. Creates nothing. |

Every spool gets its SKU, a listing link in the notes, and a tare weight. Claude tells
you which values it estimated.

## Command line tools

All read `.env` from the repository folder.

### `create_spool.py`

Creates a spool with `POST /api/public/v1/spools` and prints
`{"spool_ids": [...], "request": {...}}`. Standard library only.

```bash
.venv/bin/python create_spool.py --material PLA --color "Black" \
  --manufacturer "Panchroma" --variant "Matte" --color-hex "#1A1A1A" \
  --diameter 1.75 --density 1.24 --initial-weight 1000 --tare-weight 145 \
  --sku CA04001 --cost 19.99 --status sealed --location "Shelf A" \
  --notes "Nozzle 190-230C, bed 50-60C. Listing: https://..."
```

Options: `--material` and `--color` (required), `--manufacturer`, `--variant`,
`--color-hex`, `--status sealed|available`, `--initial-weight`,
`--remaining-weight`, `--tare-weight`, `--diameter 1.75|2.85`, `--density`, `--sku`,
`--cost`, `--location`, `--notes`, `--purchase-date YYYY-MM-DD`, `--dry-run` (prints
the request and sends nothing).

### `print_label.py`

```bash
.venv/bin/python print_label.py --spool-id 42 --manufacturer "Panchroma" \
  --material PLA --variant "Matte" --color "Galaxy Black" --copies 2
```

Options: `--spool-id`, `--manufacturer`, `--material`, `--color` (required),
`--variant`, `--copies 1-4`, `--preview out.png`, `--dry-run`, and `--base-url`,
`--printer`, `--model`, `--label` to override `.env`.

### `reprint_label.py`

```bash
.venv/bin/python reprint_label.py 42 [--copies 1] [--preview out.png] [--dry-run]
```

Reads the spool with `GET /api/public/v1/spools/42` and prints its label. Creates
nothing.

## Label layout and QR format

62 x 29 mm die-cut label, 696 x 271 dots at 300 dpi:

- **Left:** manufacturer (bold), material, product line (italic), color (bold, up
  to 2 lines). Text shrinks to fit.
- **Middle right:** QR code, full label height.
- **Far right:** Watchtower spool ID, rotated to read bottom to top.

The QR encodes a Watchtower spool link:

```
<WATCHTOWER_URL>/?spool=<id>&m=<material>&c=<color>&mf=<manufacturer>
```

Values are URL-encoded with spaces as `%20`, for example
`https://watchtower.example.com/?spool=42&m=PLA&c=Galaxy%20Black&mf=Panchroma`.

## Troubleshooting

| Problem | Fix |
|---|---|
| `WATCHTOWER_URL is missing` / `WATCHTOWER_API_KEY is missing` | Fill them in `.env`. |
| HTTP 401 or 403 from Watchtower | The API key is wrong, or lacks the `submit` scope or `filament.write` permission. |
| HTTP 400 from Watchtower | A field value was rejected; the message names it. Try `--dry-run` to see the request. |
| `Could not reach ...` | The computer can't reach Watchtower: check the URL, network or VPN. |
| HTTP 404 on reprint | There is no spool with that ID. |
| `printer did not answer` | Check `PRINTER_URI` and that the printer is on. QL printers sleep when idle; the script already retries a few times. |
| Label prints cut off or misaligned | Check that 62x29 die-cut labels are loaded and `LABEL_SIZE=62x29`. |
| `no font found` | Install Liberation or DejaVu fonts (Linux), or use macOS. |
| A create may have succeeded but you got an error | Check Watchtower before retrying, so you don't make a duplicate spool. |

## License

MIT. See [LICENSE](LICENSE).
