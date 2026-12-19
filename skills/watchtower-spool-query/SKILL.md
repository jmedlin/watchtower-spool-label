---
name: watchtower-spool-query
description: Answer questions about the filament spools in Watchtower (what do I have, how much is left, where is it, which types have more than one open spool). Read only. Use for "how much white PLA do I have?", "do I have orange PCTG?", "what's in spool 42?", "where are my TPU spools?".
---

# Query the Watchtower spool inventory

Read only: it never creates, changes or prints anything.

All commands run in the folder where the user cloned this repository (called
`$WT_DIR` below; replace it with the real path), on a computer that can reach the
Watchtower server. `.env` there holds the Watchtower URL and API key; never print it.

## Run a query
`query_spools.py` fetches every spool once and filters locally. Combine filters as
needed:
```
cd $WT_DIR
.venv/bin/python query_spools.py --material PLA --color white
.venv/bin/python query_spools.py --brand polymaker --material PLA --totals
.venv/bin/python query_spools.py --color orange --material PCTG --open
.venv/bin/python query_spools.py --id 42 43
.venv/bin/python query_spools.py --text "galaxy black"
```
Filters:
- `--brand X` (repeatable). Related brands count as one: Polymaker includes
  Panchroma, Ambrosia includes West3D, Bambu includes Bambu Lab, Prusa includes
  Prusament.
- `--material X` (repeatable). PLA also matches PLA+, PLA-CF, Silk PLA (not PCTG);
  add `=` for an exact match (`--material PLA=`).
- `--color X` (repeatable). Matches a word in the color name, or the color family of
  the spool's hex swatch (so "blue" finds "Ocean" if its hex is blue); the output
  marks which.
- `--variant X` (product line), `--location X`, `--text "words"` (all words, across
  brand, line, material, color, SKU, notes and location).
- `--open` (status not sealed) or `--sealed`. Empty spools (0 g) are hidden unless
  `--include-empty` or `--id` is given.

Views:
- default: one row per spool (id, type, hex, status, grams left, location)
- `--totals`: adds total grams, split into open and sealed
- `--summary manufacturer,material`: grams and counts per group
- `--group-by variant,material,color`: distinct types with ids
- `--open-dupes`: types that have more than one open spool (good for "what should I
  finish first?")
- `--locations`: spool count and grams per location
- `--json` for machine-readable output

## Answer
Lead with the answer ("3 spools of white PLA, 2,140 g: 1 open (#42, 610 g), 2 sealed"),
then the matching spools briefly. Grams are remaining filament (initial weight for
sealed spools). If a color matched only by swatch, say so ("#57 'Arctic' looks white
from its hex"). If nothing matched, say so and suggest a looser filter. Errors:
"missing configuration" = fill in `.env`; 401/403 = API key; "Could not reach" =
Watchtower isn't reachable from this computer.
