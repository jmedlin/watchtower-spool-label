---
name: brother-label
description: Print any label the user asks for on a Brother QL-820NWB label printer (text, QR code, image): query the loaded roll, size the label to it, show a preview, print only after a yes. Not for filament spool labels, which the watchtower-spool-label skill prints.
---

# Print a label on the Brother QL-820NWB

The user asks for a label in plain words ("label for the holiday lights box",
"QR to https://... that says Guest Wi-Fi", "print FRAGILE"). Work out the content,
fit it to whatever roll is loaded, show a preview, and print only after a yes.

## Where it runs
All commands run in the folder where the user cloned this repository (called
`$WT_DIR` below; replace it with the real path), on a computer on the same network
as the printer (a coding agent such as Claude Code or Codex running on that
computer, possibly driven from a phone, e.g. with Claude Remote Control). `.env`
there holds the printer address (`PRINTER_URI=tcp://<printer-ip>:9100`). If `.venv`
is missing, run `./setup.sh` once. Reading the loaded roll needs `snmpget`
(net-snmp; built into macOS).

## 1. Ask the printer what is loaded
```
cd $WT_DIR
.venv/bin/python label.py media
```
JSON with `label` (brother_ql id such as `62x29`, `29x90`, `62` for 62 mm continuous),
`name`, `form` (die-cut / continuous / round die-cut), `width_mm`, `length_mm`.
It reads the roll over SNMP, with the printer's status command as a fallback. Always
query; never assume a size. If it reports an `error` (no roll, unknown size, printer
asleep or unreachable), tell the user and stop. Mention the loaded size in your reply.

## 2. Decide the content
Keep it short; labels are small. Pick from these blocks, in reading order:
- `--title TEXT` big bold (the main word or name)
- `--bold TEXT` bold, normal size
- `--line TEXT` regular
- `--small TEXT` small (dates, notes)
- `--qr DATA` QR code beside the text (or on its own if there's no text)
- `--image PATH` a logo/picture, scaled to fit (thresholded to black and white)
Options: `--align left` (default centered), `--no-wrap`, `--border`,
`--length MM` for continuous rolls (wide 62 mm tape defaults to 29 mm long; narrow
tapes grow to fit the text), `--max-size N` to match the text size of an earlier
label in a set. Text auto-sizes to the largest size that fits and wraps only when
that makes it clearly bigger. Tall die-cut labels (e.g. 29x90) get the text running
along the label.

If the request is ambiguous (which words, whether to add a date or QR), make a
sensible choice and let the preview be the question; don't interview the user first.

## 3. Render and show the preview
```
.venv/bin/python label.py render --out previews/<short-name> --title "Holiday Lights" --line "Front porch · 2026"
```
It queries the roll again and writes `previews/<short-name>.png` (the exact print
image) and `previews/<short-name>-preview.png` (the label on a grey background, at
true proportions). Look at the preview yourself first: if text is cramped or tiny,
shorten it and render again. Then show the user the `-preview.png` image (attach it
to your reply; in a remote session, give its path so it can be fetched; in a local
terminal, also `open` it).

Then ask, in one line, naming the loaded roll: "Loaded: 62 x 29 mm die-cut. Print
this? (yes/no)". Ask about copies only if the user hinted at more than one.

## 4. Print only on yes
```
.venv/bin/python label.py print previews/<short-name>.png --copies 1
```
It re-checks the roll and refuses if the loaded size changed since the render
(then render again and show a new preview). The printer can be slow to wake; one
retry after a few seconds is fine, never more without telling the user.
- "no" or a change request: adjust and show a new preview. Never print without a
  yes given to the current preview.
- After printing, reply with one line: what printed, how many, which roll.

## Other label skills
Filament spool labels have their own skill (watchtower-spool-label) and scripts in
this repository; use those for spools.
