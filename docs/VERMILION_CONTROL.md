# Comparing the southern red panels

The red bands are an optional cut in the display mesh. The two surveyed windows on Skyline cover guide metres 9,946–10,010 and 11,448–11,574. The linked route uses these stations independently of odometer distance. The generator takes points from the registered carrier, preserves the old road boundary and never writes to the collision surface. An original brick-red BC1 tile repeats every 1.6 m.

## Make a matched pair

1. Save a checked private control and its `paths.json`. Use `-Package -CompactSurface -SlimMarkers -Aprons -Gutters` and the intended full set of route options. Leave out both `-VermilionReference` and `-WhiteReference`.
2. Repeat the control command with `-VermilionReference $control`. Keep the survey, placement, planting, park plan and other references unchanged. For example a planted B36 layout retains the same earlier dry flank control. Save the second manifest as `$red`.
3. To try the muted white as well, repeat the second command including `-VermilionReference $control` and add `-WhiteReference $red`. Save that manifest as `$combined`. For a white-only trial repeat step 1 with `-WhiteReference $control`.

The PowerShell build runs each required comparison before publishing a review. To repeat the checks on saved private manifests, run these commands from the project root.

```powershell
.work/tools/uv.exe run --frozen python scripts/compare_stages.py $control $red --vermilion-only
.work/tools/uv.exe run --frozen python scripts/compare_stages.py $red $combined --white-only
.work/tools/uv.exe run --frozen python integrations/visual_cost.py $combined
.work/tools/uv.exe run --frozen python -m pytest -q tests/test_vermilion_control.py
```

## What the checks establish

- The original control binds every prepared input, its own report, configuration digests and all inline texture chains. An identical marker or planting snapshot may live in a new output folder. Keep each referenced job and its local configurations available.
- The private renderer completes the existing white transfer first. It splits only registered asphalt corners, then applies the optional ochre centre bands. Existing dry flank registers remain unchanged. Exact ordered parent matching rejects overlap or a changed carrier.
- The local preview replays both disjoint cuts, checks every directed interior edge against its reverse and preserves the original perimeter. The new band mesh uses the registered tile and anchor. White and ochre stay separate.
- The red comparison expects one extra material slot, one extra material and one extra inline texture with 10,936 compressed bytes across eight mip levels. It balances new road and lining faces, final UV and vertex records, and the total display triangle delta. All other report content must agree after resolving local paths. The subsequent white comparison permits only the existing lining’s base colour to change.

## Limits and credits

On the B30 prepared road the trial covered 56.62 m² across 62 panels. It adds 2,472 triangles overall, of which 1,388 form the red lining. These values describe that replay. The checks use each job’s registered counts. Of 382 road samples in the reviewed intervals, 376 retain an existing warning. They do not measure confidence in the pigment. The shorter group fades in the orthophoto. Extent, width and colour are estimates and the LP holdout shares the same acquisition. Neither treatment implies friction, raised paint, traffic meaning or an in-game test. Check both groups from the driver’s viewpoint in matching daylight and shadow.

The reference is `routes/skyline.vermilion.toml`. The masks derive from Virtual Shizuoka FY2019 LP Ground and Ortho sheets 08MF9150 and 08MF9173, Shizuoka Prefecture via AIGID ([CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)), processed by Touge. Guide © [OpenStreetMap contributors](https://www.openstreetmap.org/copyright). See the [white finish](WHITE_FINISH.md) and [build comparison](COMPARE_STAGES.md).
