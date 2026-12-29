# Gap length lab

The [southern centre-line pass](SOUTH_DASHES.md) transfers complete white
triangles to asphalt. On the archived B37 surface that leaves only 2.40 m
of gap 105 visible within 4.20 m of shared evidence. The lab tests whether
a cut through the triangles could preserve more of the measured opening.
It holds the original road, placement, collision, other markings and all
warnings fixed. This is an offline comparison. There is no build switch.

## Reproduce locally

Use a matching forward Skyline `paths.json`, archived viewer geometry and the
licensed local FY2019 LP Ground and Ortho inputs used to generate B37. Supply
the path to the private check in place of the placeholder below. The tests
use synthetic data and need none of those files.

```powershell
uv run --frozen python scripts/gap_length_lab.py "<path to paths.json>" --archive 37
uv run --frozen pytest tests/test_gap_length_lab.py -q
```

From the local dashboard open
`/generated/projects/skyline/gap-length/index.html`. It links to the original
B37 view and source evidence. The two diagram strips are actual triangle
boundaries projected onto forward guide distance and signed cross-road offset.
They exaggerate the lateral dimension. The CSV gives both endpoints, the
measured intervals, flags, area, physical length, signed midpoint error and
cost for every gap. The JSON records the checks, input digests and held
endpoint decisions. Keep all generated files local.

The script reads the private report and prepared surface, replays the existing
dash checks and remeasures every registered window. It checks every ordered
road, white, flank and red-panel corner against the archived browser meshes.
A changed survey frame, stale evidence, incompatible foreground patch or bad
archive stops the run. The default inputs live in `data/processed/skyline`
and `site/generated/projects/skyline/history/b37`. Relocate with `--survey`
and `--viewer` (the parent of `history`). An optional `--output` must name a
dedicated `gap-length` directory. The dashboard links assume the default
location. No game, network, builder or package is needed.

## Why the opening shortened

All 422 archived endpoints match the rows selected by the existing 5 mm
inward guard. The median adjacent row pitch is 1.199 m. At gap 105 the
orthophoto indicates 11,461.6–11,466.0 m and laser intensity indicates
11,461.8–11,466.2 m. The rows at 11,461.385 and 11,466.185 m both overshoot
the shared interval. The next safe whole rows leave 11,462.584–11,464.985 m.

The lab starts 10 cm inside each shared boundary (half a sampling interval)
plus 2 mm for rounding. It requires at least 4 cm of gain and can retry
farther inward in 5 mm steps. These are conservative design choices. They
do not estimate survey error. A cut reuses one vertex per crossed edge and
splits both adjoining asphalt faces. All children follow their own original
planes. A protected neighbour keeps its old cap. The proposed gap 105 runs
from 11,461.902 to 11,465.898 m and costs 20 triangles.

Of 422 endpoints, 359 move, 61 are already close and two touch protected
geometry (106 end and 107 start). The five other Minami photo candidates
stay white. Two lack a matching laser interval, one has uncertain endpoints
and two form a sequence below the three-gap minimum. All 176 white faces
meeting those candidate windows survive and cover the fitted axis. Both
survey channels share a regional acquisition. Only three of the seven
registered gaps passed a previous complete opposite-lane endpoint search.
The archived uncertainty remains relevant.

## B37 measurements

Guide lengths use the mapped forward route. Axis lengths come from
intersecting each connected unpainted patch with the fitted centre path.
The offset is mean absolute midpoint distance from shared support, in cm.

| Selection | Shared m | Guide m, B37 → lab | Axis m, B37 → lab | Offset cm | Extra triangles |
|---|---:|---:|---:|---:|---:|
| Gap 105 | 4.20 | 2.400 → 3.996 | 2.400 → 3.996 | 11.55 → <0.01 | 20 |
| 7 Minami panel gaps | 30.00 | 22.956 → 28.364 | 22.600 → 27.955 | 15.12 → 1.50 | 98 |
| Other 204 | 886.00 | 688.043 → 845.939 | 686.597 → 844.285 | 15.66 → 0.63 | 2,760 |
| All 211 | 916.00 | 710.999 → 874.303 | 709.197 → 872.240 | 15.64 → 0.65 | 2,858 |

The split retains 95.45% of shared guide length and all 1,983 flagged
samples. It adds 1,429 shared positions, 2,714 asphalt triangles and 144
white triangles. The resulting 1,264,956 interior edges pair in both
directions with the exact original perimeter. Touched plan footprints
match before and after float32 placement. Maximum parent-plane residuals
are 0.0510 mm in the source mesh and 0.0755 mm placed. The minimum placed
face area is 10.41 mm². The unchanged collision digest covers 4,746,359
physics triangles.

At unchanged material count this projects to 2,956,020 visual triangles in
42 sections and 84,632 extra bytes of browser geometry. Separate private
UV arithmetic on one and two rings of neighbouring asphalt plus the full
white section estimated 256,212 additional uncompressed native bytes.
Both rings gave the same delta and three extra planar UV fallbacks. The
public lab does not run that private check. Any production implementation
would need fresh placed-face, UV, export-budget and driving checks. These
estimates do not predict package size, frame time or final appearance.

## Coordinates and credit

Survey coordinates use EPSG:6676 easting and northing in metres. The prepared
surface uses east, elevation and south relative to the registered origin.
Height checks use the existing fitted survey reference with its bank and
crown, without a vertical datum correction. The lab mirrors the recorded
placement in float32 centimetres.

Shizuoka Prefecture, Virtual Shizuoka FY2019 LP Ground and Ortho via AIGID,
processed by Touge under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
Guide © [OpenStreetMap contributors](https://www.openstreetmap.org/copyright)
under ODbL. See [data sources](../DATA_SOURCES.md).
