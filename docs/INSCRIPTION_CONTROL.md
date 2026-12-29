# Testing pavement lettering

The Skyline trial adds the estimated warning 料金所有リ near guide metre 12,870 on the approach to the southern toll plaza. Its hand-drawn strokes use the registered road surface and the existing white lining. The option leaves collisions, signs, pace notes and gameplay unchanged.

## Select the comparison

Start with a checked private `paths.json` for the desired full layout, called `$control` below. Keep the existing survey, park plan, marker and planting selections, and any dry reference for ochre bands. Include `-Package -CompactSurface -SlimMarkers -Aprons -Gutters`. Omit all three optional treatments from this first build.

Repeat that command with the extra options in the table. Assign each resulting private manifest to the name in the right column.

| Extra options for the repeated build | Saved manifest |
| --- | --- |
| `-InscriptionReference $control` | `$letters` |
| `-VermilionReference $control` | `$red` |
| `-InscriptionReference $control -VermilionReference $control` | `$both` |
| `-InscriptionReference $control -VermilionReference $control -WhiteReference $both` | `$muted` |

Both cuts must reference the same untreated layout. To try the [white finish](WHITE_FINISH.md) on lettering alone, add `-WhiteReference $letters` to the lettering command. Changing the filled route, planting, centre dashes or other geometry requires fresh controls for that layout. Keep the former manifests and their referenced files for repeatable comparisons.

The build runs the matching comparison before review. To audit earlier private runs independently, use the commands for the variants you prepared.

```powershell
.work/tools/uv.exe run --frozen python scripts/compare_stages.py $control $letters --inscription-only
.work/tools/uv.exe run --frozen python scripts/compare_stages.py $control $both --inscription-only --vermilion-only
.work/tools/uv.exe run --frozen python scripts/compare_stages.py $both $muted --white-only
.work/tools/uv.exe run --frozen python -m pytest -q tests/test_inscription_builder.py tests/test_vermilion_control.py
```

## What to verify

The renderer applies the dash and approach edits first. It then matches each original asphalt triangle by its ordered placed corners, applies the lettering cut, and appends the new white faces to the existing lining. Optional [red panels](VERMILION_CONTROL.md) and ochre bands follow. The lettering shares the native two-metre projection, including the optional muted finish. No lettering texture or material slot is added. A control comparison rejects extra material changes, changed surfaces, unbalanced triangle or UV counts and altered registration.

The local preview reads the same registered cuts and verifies the complete visible road perimeter and all shared edges. The B31 input rehearsal matched 61 parent faces. It added 640 display triangles overall, with 316 assigned to white. Check the driver-facing reading order and the open centres of characters from the actual approach. The airborne data supports placement. Individual stroke outlines and wear remain estimates. A successful mesh check does not certify legibility in the game.

See `routes/skyline.inscription.toml` for the registered envelopes, sources and evidence digests. Virtual Shizuoka FY2019 LP Ground and Ortho 08NF0105, Shizuoka Prefecture via AIGID ([CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)), processed by Touge. Guide © [OpenStreetMap contributors](https://www.openstreetmap.org/copyright).
