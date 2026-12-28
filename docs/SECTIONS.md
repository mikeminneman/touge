# Section notes

[Open the local notebook](http://127.0.0.1:8711/sections.html?id=weak-shoulders) to record a question, a decision or a driving observation against a distance along the road. Notes use the same survey stations as [Width review](WIDTH.md). They do not change geometry, scenery overrides or confidence flags.

## Inspect a section

1. Select a note or find a station in metres from the start of the survey. A timed run may begin farther along. A click on the chart selects a survey station. When several notes cover it, the shortest interval opens. The list keeps the others accessible.
2. The chart shows mesh width, the span between painted lines and orange ticks at flagged stations. The highlight follows the form's **From** and **To** values. Use the same number twice to record a single point. Both endpoints are included. If the interval falls entirely between samples, the evidence panel identifies the nearest station.
3. The table reports the minimum, median and maximum across the selected stations. Follow a minimum or maximum to its location. Select a flag to inspect its first occurrence. Individual reasons can overlap, so their counts may add up to more than the number of flagged stations. The three layer links open near the interval midpoint.
4. Add a label, the generation step to revisit, the source and the observation. Include dates, timestamps or a survey reference where possible. Choose **Open** for an unresolved question, **Checked** after examining the available evidence, or **Verified** when independent evidence supports the observation. State changes are manual. Verification of one observation cannot certify the entire width estimate.

[The six starting notes](../routes/hakone.sections.json) use the exact station distances behind the rounded ranges in [the width audit](WIDTH.md). For example, [weak shoulder evidence](http://127.0.0.1:8711/sections.html?id=weak-shoulders) covers 13 stations from 252.434 to 258.4244 m. [The S-bend](http://127.0.0.1:8711/sections.html?id=s-bend) covers 147. The live evidence reflects the current build, while the note preserves what the reviewer wrote.

## Keep and share a draft

**Save note** writes the entire notebook to browser storage for this local address, project and survey frame. Save before navigating or exporting. **Export JSON** downloads a complete draft. **Import JSON** validates the file before offering to replace the browser copy. It never merges files. **Restore project notes** explicitly replaces the browser copy with the last generated notebook. Export first if you want to keep both.

If another tab changes the notebook, a later save in this tab keeps a separate in-memory copy. Export it before reloading. The same advice applies if storage is blocked or full. An unreadable browser draft can be downloaded for recovery. A different survey frame opens a separate notebook. Recheck station references against the new survey before transferring observations.

**Copy review prompt** prepares a request for `$touge-road-review` covering the saved note, survey frame, step, range and sources. It makes no external request. Review the copied text before sharing. If the note exists only in this browser, include the exported draft so the reviewer can retain other changes. Keep private footage, identifying information and restricted assets out of files intended for publication.

## Validate and rebuild

From the project root, validate an exported draft and inspect the evidence for a saved project note.

```powershell
uv run --frozen touge notes --project hakone --check path/to/draft.json
uv run --frozen touge review --project hakone --section-id s-bend
```

Review the diff before replacing `routes/hakone.sections.json` with the approved complete file. Refresh the generated notes from that file without rebuilding the mesh.

```powershell
uv run --frozen touge notes --project hakone --site
node --test site/sections.test.mjs
```

Reload the page and use **Restore project notes** if an older browser draft still takes precedence. For another generated road, substitute its project ID in the commands and use `/generated/projects/<id>/sections.html` on the local site. The page reads `generated/width.json` and `generated/sections.json` relative to its own directory. A missing notes file starts an empty notebook.

## File format

Version 1 requires exactly `version`, `project`, `frame` and `sections`. Copy the project ID and frame from that project's width survey. The frame identifies its ordered survey coordinates. The sections array can be empty and ranges may overlap.

| Field | Requirement |
| --- | --- |
| `id` | Unique, 1–64 ASCII letters, digits, underscores or hyphens |
| `start`, `end` | Finite numbers in metres within the surveyed range, start ≤ end |
| `label`, `step`, `source`, `note` | Nonblank strings up to 100, 60, 240 and 4,000 Unicode code points respectively |
| `state` | `open`, `checked` or `verified` |

All fields are required. Extra fields, duplicate IDs, foreign frames and width correction files are rejected. See the [browser implementation](../site/sections.js) and [CLI validator](../src/touge/notes.py).
