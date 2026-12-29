# Isolating southern centre-line gaps

Use `-SouthDashesReference` to transfer the [reviewed southern gaps](SOUTH_DASHES.md) back to asphalt in a private display. The road retains its original collision surface. This pass reassigns existing triangles and adds no faces, slots or textures. A moved face is a material change at a particular location, so the comparison still flags a visual geometry difference.

## Reproduce a matched trial

Use a checked private `paths.json` with `-CenterDashes`, `-Gutters` and the existing full layout as `$control`. The untreated control includes the selected approach, park, flank and planting options. It excludes the southern extension, lettering, red panels and white pigment trial.

Repeat the same build command with the appropriate extra options.

| Extra options | Resulting manifest |
| --- | --- |
| `-SouthDashesReference $control` | `$south` |
| `-SouthDashesReference $control -InscriptionReference $control -VermilionReference $control` | `$all` |
| `-SouthDashesReference $control -InscriptionReference $control -VermilionReference $control -WhiteReference $all` | `$muted` |

The three geometry options can also be used in pairs. All selected geometry references must resolve to the same job. The [white pigment](WHITE_FINISH.md) needs a separate verified job with those same geometry choices. Retain all matched control manifests, files and configurations.

The build invokes the corresponding comparison before publishing a review. These commands repeat the comparisons separately.

```powershell
.work/tools/uv.exe run --frozen python scripts/compare_stages.py $control $south --south-dashes-only
.work/tools/uv.exe run --frozen python scripts/compare_stages.py $control $all --south-dashes-only --inscription-only --vermilion-only
.work/tools/uv.exe run --frozen python scripts/compare_stages.py $all $muted --white-only
.work/tools/uv.exe run --frozen python -m pytest -q tests/test_south_control.py tests/test_south_dashes.py
```

## Interpret the checks

The renderer processes the ordinary dashes and approach first. It then returns the selected white faces to asphalt, adds the optional [inscription](INSCRIPTION_CONTROL.md), adds the optional [red panels](VERMILION_CONTROL.md) and applies any ochre flanks. The visual report must balance both the original white vertex count used by the two-metre projection and the final wrapped UV records. These counts can differ. Fewer white records can shrink the exported display even as the road grows. The total triangle count must stay constant for southern dashes alone.

The preview checks the final road edge pairs against the original perimeter. Review each group in both directions and leave uncertain stretches and existing road warnings visible. Verification of the offline transfers does not establish in-game visibility or the current condition of the lines.

Source limits and credits are recorded in `routes/skyline.south-dashes.toml`. Virtual Shizuoka FY2019 LP Ground and Ortho, Shizuoka Prefecture via AIGID ([CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)), processed by Touge. Guide © [OpenStreetMap contributors](https://www.openstreetmap.org/copyright).
