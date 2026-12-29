# Reviewing roadside beams

The Skyline survey shows some raised lines above open shoulders and others embedded in steep ground. Inspect the [local rail profiles](http://127.0.0.1:8711/generated/projects/skyline/rails/index.html) and [registered colour strip](http://127.0.0.1:8711/skylines.html?m=5775) together. Treat the rail asset as a provisional interpretation. Airborne returns alone cannot distinguish metal, timber and concrete.

Distances below use the forward fitted road arc in metres. The aerial strip slider follows the guide. The two new beams correspond to guide 5,764.3–5,788.0 m and [5,800.6–5,809.1 m](http://127.0.0.1:8711/skylines.html?m=5805). The survey uses east, north in EPSG:6676, with the original LP height reference. Right and left follow the direction of travel.

## Skyline decisions

| Location | Observations | Decision |
| --- | --- | --- |
| Ashinoko right 5,767.68–5,791.16 m | 83 elevated returns with a maximum gap of 0.92 m. Median height above local ground 0.65 m. Minimum road edge margin 2.12 m. | Preview a provisional beam through the supported interval. Keep 47 flagged width rows. |
| Ashinoko right 5,803.64–5,812.10 m | 50 elevated returns with a maximum gap of 0.74 m. Median height 0.72 m. Minimum margin 2.29 m. | Preview a shorter beam. Keep 17 flagged width rows. |
| Ashinoko right near 5,699–5,713 m and 6,111–6,127 m | Strong bright lines lie roughly 0.8 m inside and outside the proposed traces respectively. | Leave both unresolved. Do not move the survey to match the imagery. |
| Kojiri left 1,428.04–1,437.54 m | The inferred beam lies a median 0.09 m in plan from a wall candidate. The ground rises 1.99 m. | Defer the beam. The wall remains withheld after a terrain mismatch. |
| Kojiri left 1,608.0–1,617.5 m and 3,687.7–3,698.7 m | Already placed wall traces overlap both inferred spans. Median offsets are 0.19 and 0.21 m. The ground rises 1.86 and 1.48 m. | Defer the two likely duplicate beams. Keep the wall records and their original checks. |

The [connected route overrides](../routes/skyline.overrides.json) set only `preview` and `note` for three inferred rails. They retain those observations in the inventory and defer 28.69 m of previously placed geometry. A barrier can coexist with a steep bank. Ten other placed traces with raised ground behind them retain their previous decisions pending more evidence.

The two proposed traces cover 31.94 m along the road. Their estimated base polylines total 34.77 m because the verge follows the outside of a bend. The original 251 rail detections and these two proposals make 253. The subsequent [short-break review](RAIL_OCCLUSION.md) supports two separate connections to an earlier trace, bringing the linked inventory to 255 before any manual skips. A separate placement check decides what actually renders.

## Rebuild and audit

Use the local survey cache and the six completed sections from [the linked stage instructions](JUNCTIONS.md). These commands do not install anything in the game.

```powershell
uv run --frozen touge generate --project skyline --site
uv run --frozen touge validate --project skyline
uv run --frozen python -m touge.rail_evidence --project skyline --out site/generated/projects/skyline/rails
uv run --frozen python -m touge.reviewed_rails data/processed/skyline data/processed/ashinoko right 110 111 112 113
uv run --frozen python -m touge.reviewed_rails data/processed/skyline data/processed/ashinoko right 117
uv run --frozen pytest -q tests/test_reviewed_rails.py tests/test_link_scenery.py tests/test_rail_evidence.py
```

The last two measurement commands are read-only. They report road frames, the count of selected returns, the largest gap and the outer centimetre bounds of each run. A gap over one metre starts a new run. The 12 m search windows overlap by 6 m. Count each source row once across their union. The final curved polyline can collect a different count on reinspection because it uses a fresh 18 cm corridor. See `echo_rows` for the review count and `beam_evidence` for the fitted trace check.

Inspect the resolved features in PowerShell.

```powershell
$inventory = Get-Content -Raw -LiteralPath data/processed/skyline/scenery.geojson | ConvertFrom-Json
$inventory.unmatched_overrides
$inventory.features.properties |
    Where-Object { $_.method -eq 'reviewed_elevated_band' -or ($_.category -eq 'guardrail' -and $_.override) } |
    Select-Object id, start_m, end_m, side, preview, confidence, flagged_width_rows, review_warnings, note
```

The SQLite file beside the GeoJSON separates detections, overrides and placements. An empty unmatched override list means every requested ID was found. For actual placement status, add `--placements $paths.prepared` to the rail evidence command using the current private [build manifest](JUNCTIONS.md#inspect-the-private-build). It rejects a prepared inventory with a different scenery hash.

## Review another road

1. Generate the connected survey and run `touge.rail_evidence` with that project ID. Read `search` in its local `review.json`. Use the section start and a window start to calculate the zero-based index by rounding their difference divided by six. Choose a side and consecutive isolated windows. Inspect existing and manually suppressed traces first.
2. Run `touge.reviewed_rails` with the processed route directory, processed source section directory, side and indices. Compare the measured interval with evidence in registered imagery. The helper only measures returns. It leaves interpretation and any decision to select a window to the reviewer.
3. For a supported run, copy the structure of [skyline.rails.toml](../routes/skyline.rails.toml) into `routes/<connected-project>.rails.toml`. Set the target frame once. Each beam records the source section and frame, side, window indices, limits, count and photo review. Bound each run separately. Omit this file to use the ordinary linked inventory.
4. Regenerate the connected route. It reprojects the original section cloud and rechecks the beam and ground. Changed frames, counts or bounds, missing support, conflicting profiles, proximity to existing or suppressed lines, self-intersection and insufficient pavement clearance stop the review before the scenery database is replaced. Investigate failures against the original measurements.
5. Keep manual edits in `routes/<connected-project>.overrides.json` keyed by the resulting feature ID. Use `"preview": false` to defer a candidate while retaining the observation. To roll back, remove just the reviewed beam entries and the relevant override fields, preserving unrelated edits. Remove the optional TOML when its last beam is withdrawn. Regenerate and check for unmatched edits.

## Evidence and limits

The review selects non-ground returns 0.4–1.1 m above the estimated road tangent, within 18 cm of a beam fitted on alternating metres. The remaining metres check that support repeats. The first and last supported returns set the limits. At intervals of at most 0.8 m, a local median estimates offset, ground and height within 0.65 m along the line. Each estimate requires class 2 ground under the beam and 0.2–0.6 m behind it. The fit restores grade, bank and crown when deriving base coordinates. The 0.25 confidence is a conservative review flag. It has no probability calibration. Post height and thickness remain estimates.

For the visual check, sample the original 20 cm TIFF with its world file. Ashinoko uses sheets 08MF8059 and 08MF8069. The Kojiri profiles use 08MF7077 and 08MF8027. At each station compare luma with both flanks 0.4 m away. Count a pale streak when both flanks reach 45 on a 0–255 scale and the line exceeds the brighter flank by at least 15. On the first new run, three overlapping windows had a peak 0.2–0.4 m outward on 57%, 75% and 61% of samples. The second run had a partial peak 0.2 m outward on 48%. Paint, vegetation, camera angle and shade can all confound this check. No image shift or global correction was applied.

For the Kojiri check, divide each span into approximately 2 m intervals. Compare median class 2 height 0.20–0.45 m roadward of the line with 0.20–0.60 m outward. On all fifteen intervals the rise exceeded 0.50 m and the rear ground reached within 0.12 m of the upper band or higher. The median rises in the table refer to these paired differences. The ground and raised returns share the same flight. The orthophoto provides a separate visual cue. Independent vehicle-mounted confirmation is still open.

Source credit — 静岡県 VIRTUAL SHIZUOKA（静岡県3次元点群データ）, FY2019 LP Ground and Ortho, processed by Touge. [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). See [survey provenance](../DATA_SOURCES.md).
