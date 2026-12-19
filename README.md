# Watchtower spool labels and inventory skills

Photograph a filament spool, and an AI agent (Claude, or ChatGPT's Codex) adds it to
your [Watchtower](https://watchtower3d.com) inventory and prints a QR label for it on
a Brother QL-820NWB label printer. The same tools also answer questions about your
inventory, move spools between locations, and print any other label you ask for.

This repository has two parts:

- **Command line tools** (Python) that talk to Watchtower's public API and to the
  Brother printer. They work on their own, without any AI.
- **Four agent skills** in `skills/` that teach the agent the workflows:

| Skill | What it does |
|---|---|
| `watchtower-spool-label` | Spool photo -> look up the product -> create it in Watchtower -> print 2 labels (new) or 1 (opened). Also batch mode and reprints. |
| `watchtower-spool-query` | Read-only questions: "how much white PLA do I have?", "which types have more than one open spool?" |
| `watchtower-spool-move` | Change spool locations: "move 42 and 43 to Shelf A". |
| `brother-label` | Any other label (text, QR, image): checks the loaded roll, shows a preview, prints only after a yes. |

![Example label](docs/label-example.png)

## How the spool workflow works

1. You say whether the spool is **new** (sealed) or **opened**, and send a photo of
   the spool or its box. For an opened spool you also give its total weight in grams
   (filament + spool).
2. The agent reads the brand, material, product line, color, net weight, diameter and
   SKU from the photo.
3. It looks the product up on the maker's store for the color hex, density, SKU, price
   and listing link, and finds the empty spool (tare) weight: printed on the spool or
   box, else [SpoolmanDB](https://github.com/Donkie/SpoolmanDB), else
   [theemptyspool.cc](https://theemptyspool.cc/).
4. It creates the spool in Watchtower with `create_spool.py`
   (new: status `sealed`; opened: status `available` with remaining weight =
   total weight minus tare).
5. It prints the label with `print_label.py`: **2 copies for a new spool** (one for
   the box, one to keep inside it for when it's opened) and **1 for an opened spool**.

**Batch mode:** say "batch: all new, location Shelf A", then send photos; each one
gets that status and location until you say the batch is done. **Reprint:** "reprint
42" prints the label of an existing spool again.

## Requirements

- A running **Watchtower** install and a public API key for it
  (My Account -> API Keys; the key needs the `submit` scope and the
  `filament.write` permission).
- A **Brother QL-820NWB** on your network, loaded with **62 x 29 mm die-cut labels**
  (DK-1209) for spool labels. Other printers and label sizes are not supported for
  spool labels. (`label.py` for general labels adapts to whatever roll is loaded.)
- **Python 3.9+** on a computer that can reach both Watchtower and the printer.
  Developed on macOS; Linux works too (it falls back to Liberation or DejaVu fonts).
  `label.py media` needs `snmpget` (net-snmp: built into macOS, `apt install snmp`
  on Debian/Ubuntu).
- An AI agent that supports skills: **Claude** (Claude Code, or the Claude apps) or
  **ChatGPT / Codex** (Codex CLI, IDE extension or the ChatGPT desktop app).

**Where it runs:** the scripts must run on a computer that can reach your Watchtower
server and the printer, so the agent has to run there too: for example Claude Code
or Codex on that computer. To use it from your phone, drive that computer's agent
remotely (e.g. Claude Code Remote Control from the Claude mobile app). A cloud-only
chat can't reach a printer on your home network.

## Setup

```bash
git clone https://github.com/jmedlin/watchtower-spool-label.git
cd watchtower-spool-label
./setup.sh
```

`setup.sh` creates a `.venv`, installs the dependencies from `requirements.txt`, and
copies `.env.example` to `.env`. Then edit `.env`:

| Key | Required | Example | What it is |
|---|---|---|---|
| `WATCHTOWER_URL` | yes | `https://watchtower.example.com` | Your Watchtower install. Also the base URL encoded in label QR codes. |
| `WATCHTOWER_API_KEY` | yes | `wt_...` | Watchtower API key (submit scope + filament.write). |
| `PRINTER_URI` | yes (to print) | `tcp://192.0.2.10:9100` | The printer's network address. Or set `PRINTER_HOST=192.0.2.10` (and optionally `PRINTER_PORT`). |
| `PRINTER_MODEL` | no | `QL-820NWB` | Default `QL-820NWB`. |
| `LABEL_SIZE` | no | `62x29` | Default `62x29`, the only size the spool label supports. |
| `DEFAULT_LOCATION` | no | `Shelf A` | Watchtower location for new spools when none is named. |

Real environment variables override `.env`. Nothing has a built-in default server or
printer address: a script that needs a missing value stops with
`error: missing configuration: ...`. `.env` is git-ignored; keep it private.

Check everything without printing or creating anything:

```bash
.venv/bin/python print_label.py --spool-id 42 --manufacturer Panchroma \
    --material PLA --variant Matte --color "Galaxy Black" \
    --preview /tmp/label.png --dry-run
.venv/bin/python query_spools.py --totals
```

## Installing the skills

Each skill is a folder under `skills/` with a `SKILL.md`. The skills refer to the
folder where you cloned this repository as `$WT_DIR`. Either replace `$WT_DIR` in
each `SKILL.md` with the real path (for example `~/watchtower-spool-label`), or run
the agent from the repository folder so the commands work as written. You may also
want to edit the example brand -> store table in
`skills/watchtower-spool-label/SKILL.md` for the stores you buy from.

### Claude

- **Claude Code:** copy (or symlink) the skill folders into `~/.claude/skills/`:
  ```bash
  mkdir -p ~/.claude/skills
  for s in skills/*/; do ln -sfn "$PWD/$s" ~/.claude/skills/"$(basename "$s")"; done
  ```
  Then start `claude` in this folder and send a spool photo with "new spool".
- **Claude apps (claude.ai, desktop, mobile):** zip each skill folder (for example
  `cd skills && zip -r watchtower-spool-label.zip watchtower-spool-label`) and upload
  it under Settings -> Capabilities -> Skills. The commands still have to run on the
  computer that can reach Watchtower and the printer (see "Where it runs").

### ChatGPT / OpenAI Codex

Codex reads the same skill format (a folder with a `SKILL.md`). The local Codex CLI
and IDE extension are included with ChatGPT plans, including Free.

1. Install the Codex CLI and sign in with your ChatGPT account:
   ```bash
   npm i -g @openai/codex     # or: brew install codex
   codex                      # first run asks you to sign in
   ```
2. Install the skills for your user (or put them in `.agents/skills/` inside this
   repository instead):
   ```bash
   mkdir -p ~/.agents/skills
   for s in skills/*/; do ln -sfn "$PWD/$s" ~/.agents/skills/"$(basename "$s")"; done
   ```
3. Run Codex **from this repository folder**, so the scripts and `.env` are found,
   and send a photo:
   ```bash
   cd ~/watchtower-spool-label
   codex -i spool.jpg "New spool"
   ```
   You can also paste an image into an interactive `codex` session. Codex picks the
   skill when the request matches its description; to call one by name, type
   `$watchtower-spool-label` (or use `/skills`). In the ChatGPT desktop app, type `@`
   and pick the skill.

Codex asks before running commands or using the network depending on its approval
settings; allow it to run the scripts in this folder and to reach your Watchtower
server, the printer and the web (for product lookups).

## Using it

| You say | What happens |
|---|---|
| "New spool" + photo | Creates a sealed spool, prints 2 labels. |
| "Opened, 812 g" + photo | Creates an available spool with remaining = 812 minus tare, prints 1 label. |
| "Batch: all new, location Shelf A", then photos | Applies new + location to each photo until you say the batch is done; ends with a summary. |
| "Reprint 42" | Reads spool 42 from Watchtower and prints 1 label. Creates nothing. |
| "How much black PETG do I have?" | Lists matching spools and total grams. |
| "Move 42 and 43 to Shelf A" | Changes only their location. |
| "Print a label that says FRAGILE" | Shows a preview of a label sized to the loaded roll; prints after you say yes. |

## Command line tools

All read `.env` from the repository folder. Every script has `--help`.

| Script | What it does |
|---|---|
| `create_spool.py` | `POST /api/public/v1/spools`; prints `{"spool_ids": [...], "request": {...}}`. `--dry-run` sends nothing. |
| `print_label.py` | Renders the 62 x 29 mm spool label and prints it (`--copies 1-4`, `--preview out.png`, `--dry-run`). |
| `reprint_label.py <id>` | Reads a spool from Watchtower and prints its label. Creates nothing. |
| `query_spools.py` | Read-only filters and totals over the inventory (`--brand`, `--material`, `--color`, `--open`, `--totals`, `--summary`, `--open-dupes`, `--locations`, `--json`). |
| `move_spool.py <ids> --to "<location>"` | Changes only the location (`--dry-run`; `--new-location` to allow a location no spool uses yet). |
| `spool_tare.py` | Looks up empty spool weights and color hex codes in SpoolmanDB. Downloads the database on first use and caches it in `.cache/` (refreshed after 30 days or with `--refresh`). |
| `label.py` | General labels: `media` (what roll is loaded), `render` (text, QR, image, sized to the roll), `print`. |
| `wtconfig.py` | Shared `.env` / configuration loading. |

Example:

```bash
.venv/bin/python create_spool.py --material PLA --color "Black" \
  --manufacturer "Panchroma" --variant "Matte" --color-hex "#1A1A1A" \
  --diameter 1.75 --density 1.24 --initial-weight 1000 --tare-weight 145 \
  --sku CA04001 --cost 19.99 --status sealed --location "Shelf A" \
  --notes "Nozzle 190-230C, bed 50-60C. Listing: https://..."
.venv/bin/python print_label.py --spool-id 42 --manufacturer "Panchroma" \
  --material PLA --variant "Matte" --color "Black" --copies 2
```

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
| `error: missing configuration: ...` | Fill in the named keys in `.env`. |
| HTTP 401 or 403 from Watchtower | The API key is wrong, or lacks the `submit` scope or `filament.write` permission. |
| HTTP 400 from Watchtower | A field value was rejected; the message names it. Try `--dry-run` to see the request. |
| `Could not reach ...` | This computer can't reach Watchtower: check the URL, network or VPN. |
| HTTP 404 on reprint | There is no spool with that ID. |
| `printer did not answer` | Check `PRINTER_URI` and that the printer is on. It sleeps when idle; the scripts retry a few times. |
| `label.py media` reports no media | Install `snmpget` (net-snmp), check the roll and that the cover is closed. |
| Label prints cut off or misaligned | Check that 62 x 29 mm die-cut labels are loaded. |
| `no font found` | Install Liberation or DejaVu fonts (Linux), or use macOS. |
| A create may have succeeded but you got an error | Check Watchtower before retrying, so you don't make a duplicate spool. |

## License

MIT. See [LICENSE](LICENSE).
