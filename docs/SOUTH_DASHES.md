# Southern centre-line interruptions

The optional `-SouthDashesReference` pass moves 5,113 complete visual
triangles from the original white centre line to the existing asphalt
material. The road geometry, collision and driving line stay unchanged.
It costs zero triangles, textures and material sections. UV records change
when the builder projects and wraps the two materials.

## Measured coverage

The [review register](../routes/skyline.south-dashes.toml) uses forward
Skyline guide metres in the EPSG:6676 easting/northing survey frame.
Vertical checks use the original fitted survey elevation, bank and crown.
These ranges describe the spread of the accepted groups. The gaps between
groups stay untouched.

| Survey section | Guide range (m) | Groups | Gaps | Display length (m) | White faces transferred | Flagged samples retained |
|---|---:|---:|---:|---:|---:|---:|
| Shakushi | 7,913.8–9,700.0 | 8 | 63 | 213.57 | 1,483 | 594 |
| Minami | 10,852.2–12,771.4 | 15 | 131 | 439.51 | 3,236 | 1,214 |
| Hakone Pass | 13,152.4–13,421.8 | 4 | 17 | 57.91 | 394 | 175 |
| **Total** | | **27** | **211** | **711.00** | **5,113** | **1,983** |

Shizuoka Prefecture's Virtual Shizuoka FY2019 LP Ground and Ortho via
AIGID are processed by Touge under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
The guide is © [OpenStreetMap contributors](https://www.openstreetmap.org/copyright)
under ODbL. The orthophotos and airborne returns belong to the same regional
programme. The 3,267 held laser returns inside the test gaps support
repeatability only. This is a visual interpretation of the survey year.

Each row gives both photographic endpoints, then both LP intensity endpoints.
The [existing evidence checks](CENTER_DASHES.md) require continuous ground
support, neighbouring bright strokes on both sides, dark asphalt and agreeing
held returns. Median neighbouring photo contrast is 49.42 levels, compared
with 5.01 in the gaps. Median LP intensity relative to adjacent asphalt is
2.50 on neighbouring strokes and 1.04 in gaps. The held medians are 2.47
and 1.03 respectively. Only sequences of three or more with 8.75–11.25 m
pitch qualify. No missing observation is inferred from cadence.

**Uncertainty remains in every interval.** All road review flags survive.
Alternate stripe roles and the turnout beyond the southern toll station
still need inspection. Exact fading, colour and present-day width remain
unconfirmed. Intersecting the two measurements supplies 916.0 m of
potential interruptions. Snapping inward to complete mesh rows retains
711.0 m, so some white strokes still look long. The transfer area is
141.83 m².

The earlier 22 Shakushi interruptions remain a separate pass. The red panel
run at 9,947–10,009 m has a supported continuous centre. At Minami seven
of twelve candidates alongside the panels pass the sequence checks. A
separate sensitivity test using only the opposite lane as asphalt control
kept all seven gap interiors dark. Only three passed a complete second
endpoint search with that narrower control. Leave the other five candidates
of the original twelve unchanged. The approach lettering and toll opening
at 12,800–13,120 m are outside the register.

## Reproduction and checks

Use `-CenterDashes` and supply the matching original untreated `paths.json`
to `-SouthDashesReference`. The control must have the same placement,
surface, approach marks, flank options and planting. When requesting
letters or panels in the same build, point `-InscriptionReference` and
`-VermilionReference` to this same untreated control. A subsequent white
material comparison needs the matching completed geometry as its own
reference. Omitting the switch retains the original decisions.

The [adapter](../integrations/south_dashes.py) remeasures the registered
bands in ten local survey windows. It checks each survey frame, all retained
evidence and warnings at six-decimal precision, and exact original XYZ
triplets in each band. A failed check stops the pass. To review another
road, register its own observations and measured triangles against its own
frames. Never extend a sequence into an unsupported gap.

The original white stream participates in road-edge processing. The adapter
records selected placed corners before compaction, maps the IDs through
earlier white transfers, and acts after optional approach marks. It preserves
complete transverse row caps and rejects notches, repeated IDs, disconnected
faces, changed winding or altered neighbour edges. Later lettering, panel and
flank cuts must leave each selected ordered triple in asphalt exactly once.
The local viewer runs the same partition against the surviving white after
the independent tarmac cuts and before appending lettering.

In the matched local placement the smallest selected face measured
8.57 mm² and minimum upward component was 0.9906. Independent predictions
for all 15,339 placed corners and the white UV count matched the isolated
builder harness. It released 4,218 unwrapped or 4,269 wrapped white records.
The reduced road harness used planar asphalt UV fallback on 18 faces.
Inspect texture joins at speed. Whole-stage resource use and drive quality
still require the completed private build.

Run the focused tests with
`uv run --frozen pytest -q tests/test_south_dashes.py tests/test_center_dashes.py tests/test_fork_paint.py`.
Use the wrapper's normal report verification for the full ledger and baked
contact checks. Prepared survey inputs and reports stay private.
