---
name: watchtower-spool-move
description: Move one or more filament spools to a different location in Watchtower (e.g. "move 42 and 43 to Shelf A", "put the open Galaxy Black on the rack"). Changes only the spool location.
---

# Move spools to a new location in Watchtower

Changes only the `location` field of existing spools (PATCH /api/public/v1/spools/{id}).
It never creates, deletes, reweighs or relabels a spool.

All commands run in the folder where the user cloned this repository (called
`$WT_DIR` below; replace it with the real path), on a computer that can reach the
Watchtower server. `.env` there holds the Watchtower URL and API key; never print it.

## 1. Work out which spools
- The user gives ids: use them. Ignore other numbers written on spools unless the user
  says they are Watchtower ids.
- The user describes spools ("the open Galaxy Black", "all the pink ASA"): find them
  with the query script first, e.g.
  `.venv/bin/python query_spools.py --text "galaxy black" --open`
  If more than one spool fits and they didn't say "all", list them and ask which.

## 2. Work out the location
List the locations already in use with `.venv/bin/python query_spools.py --locations`
(move_spool.py also prints them when a name doesn't match). Map loose wording to an
existing one ("the rack" -> whichever location is a rack). Case and spacing are matched
automatically. A name nobody uses yet is refused unless `--new-location` is passed:
only pass it when the user clearly names a new place, and tell them you created it.

## 3. Dry run, then move
```
cd $WT_DIR
.venv/bin/python move_spool.py 42 43 --to "Shelf A" --dry-run
.venv/bin/python move_spool.py 42 43 --to "Shelf A"
```
- The dry run prints `#id spool: old -> new [dry run, not sent]`; spools already there
  show `[already there]` and are skipped.
- When the user named the spools and the place plainly, run the real move right after
  the dry run without asking again. If you had to guess the spools or the place, show
  the dry run and ask first.
- Unknown id: the script stops before changing anything. Exit 1 with `HTTP ...` in a row
  means that spool failed; the others still moved. 401/403 = API key problem;
  "Could not reach" = Watchtower isn't reachable from this computer. Moves are safe to
  re-run.

## 4. Reply
One line per spool: `#id Brand Line Material Color: old -> new`, plus any that were
already there or failed.
