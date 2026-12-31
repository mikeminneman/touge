# Skyline civil clearances and low grass

Local preview for **Detailed 4.201**, frame `a4d5ebe7fbf8424ccc68`. The lead owns the combined preview and workboard. Keep the existing stage, mesh, manual edits, collision, installed package and all other planting layers unchanged.

## Which mask to use

| Profile | Scope | Private cache |
| --- | --- | --- |
| `4.201-civil-v1-f3c7fc7c3a86` | All ordinary plants and control comparisons | `.work/skyline/growth/limits.npz` |
| `4.201-civil-v1-f3c7fc7c3a86-lawn-ae7f071498b8` | Only the named `turf` preview layer, on eight reviewed patches | `.work/skyline/growth-limits/selective/limits.npz` |

Use local B43 **east, north** in metres. Subtract (43072.8238889594, −82134.17447920142) from EPSG:6676 east and north. The query is horizontal. Local terrain heights use LAS height minus 907.9273217012517 m. Stage IR records use local east, absolute LAS height, local south.

```python
from integrations import growth_limits as gl

model = gl.load()                            # once per process
q = model.query(xy)                          # or model.query(east, north)
ok = q.allowed(radius_m, height_m)           # vector or scalar sizes
ok_direct = model.allowed(xy, radius_m, height_m)
paved = model.pavement(xy)
replay = gl.Clearance(q.hard_m, q.soft_m, q.pavement_m)
```

Keep all three float64 arrays in the original site order. Validate both `version` and `sites` before replay. The optional `hard_reason` and `soft_reason` arrays report one nearest feature with deterministic ties. Distances are zero inside a footprint. The hard distance includes pavement.

* **Physical holds** include rendered pavement, paint, parking and service pads, the underlying collision road ribbon, gutters, kerbs, water, walls, tolls, buildings, fixtures, poles and posts. The 31 event assets use 27 padded footprints plus the transformed bounds of every attachment. Both gantries have 2.25 m reserves. The 334 Lake View apron faces remain protected even where collision describes grass.
* **Inferred hard holds** add mapped roofs, lots, 22 access corridors, 35 turnout bands and two Lake View reservations. Assumed half-widths are 1.55 m for tracks, 1.95 m for service or single lanes, otherwise 3.25 m. They are visual safeguards. The limits do not establish survey boundaries or access rights.
* **Soft holds** include the 0.65 m mowing band around rendered pavement, paths, median grass, wires and rail spans. Low cover can pass beneath rails away from posts. Of 24,004 lower spans, 4,863 have insufficient or unconfirmed clearance at the 0.22 m test and remain hard.

Supply maximum plan reach and height above pivot including tilt, motion and tolerance. Up to 0.18 m high, require hard clearance strictly greater than radius plus 0.025 m. Taller plants need hard clearance above radius plus 0.08 m and soft clearance above radius plus 0.10 m. These are procedural art margins. Contact, evidence, sightlines and existing vegetation require separate checks.

## The eight openings

The optional profile moves **190.68 m²** of `turnout` and `lot_reserve` intersections into the low-only soft class (`median`). Every physical, mapped, event and pavement layer stays intact. Patch coordinates are forward and left of the guide tangent, stored in `growth_limits_selective.PATCHES`. Use the local `.work/skyline/growth-limits/selective/turf-site-plan.png` overlay to inspect placements.

| Guide reference | Evidence from the FY2019 orthophoto | Fitted clumps |
| --- | --- | ---: |
| Hakone 715 m | Splitter between approach and service road, two shoulders clear of stalls and equipment | 238 |
| Lake View 10,960 m | Three planted pockets and a narrow bank outside the southern row | 34 |
| Minami bend 11,453 m | Small right verge entering the bend before the existing pilot | 29 |

Leave the southern toll parking, buildings, driveways and parked vehicles protected. At timed zero a separate −15 to +55 m review hold caused the start gap. The civil option leaves that hold alone. The main Minami pilot already has retained cover.

All **875,677** sites have identical pavement distances in both profiles. At 0.165 m radius and 0.12 m height the comparison admits 271 additional sites. Twenty-one of these centres lie just outside the removed area with blades reaching into it. No tall probes gained access. The stricter soft buffer would remove up to four tall probes at the tested radii, so keep other layers on the original profile.

## Fitted preview and verification

The additive 16-column stream `.work/skyline/growth-limits/selective/turf.jsonl` uses `touge_mat_skirt`, layer `grass`, role `mow`. SHA-256 is `0d6265c693b4c78cbccc83f14ec62d92dd31af7aae4e501d78c964ef0f12f294`. Its receipt is `turf.json`. The fit varies reach and yaw, which explains the difference from a fixed-radius probe.

- Of 388 candidate centres, 378 had a direct survey fit within 0.32 m, support in at least four neighbouring cells including the centre and suitable ground. Managed and unknown areas also needed repeated low or middle returns. After screening retained planting and nine v3 layers, 350 reached fitting. All 301 accepted placements require the optional mask. The aerial interpretation and grass are procedural. Height returns alone cannot distinguish a shrub from a vehicle.
- All 134 vertices across three LODs contributed to transformed bounds. The packed records were decoded again. Across 19,565 contact samples at the 26 distinct basal endpoints and edge subdivisions, burial was 11.0–82.73 mm. Maximum top including 15 mm tolerance was 179.14 mm above pivot. Minimum pavement clearance after padded reach was 0.428 m. Minimum hard clearance was just over 25 mm after that padding.
- No protected intersections on 69,960 Fuji, 30,116 Ashi and 29 plus 504 additional lake segments with a further 0.25 m cylinder margin. Confirm later additions against the combined preview separately. No in-game drive was performed.

## Five camera locations on v5

The bank layers are separate additions to the `cb00bb6b…` preview. Both use the **original civil profile**. The earlier 301-clump `turf` layer remains the only consumer of the eight openings. The local `.work/skyline/growth-limits/lawn/lawn-plan.png` shows the new candidates.

| File in `.work/skyline/growth-limits/lawn/` | Fitted sites | Scope |
| --- | ---: | --- |
| `lawn.jsonl` | 19,018 | Hakone 6,236, Lake View 1,368, southern toll 6,300, finish 5,114 |
| `lawn-nagao.jsonl` | 3,216 | **Separate preview exception to the old −15 to +55 m timing hold.** Keep the depression, possible crossing and all approach sight margins open. |

At Nagao the closest left strip is inside the approach-to-hollow protection. At Hakone the foreground beside the booth is a service turnout. At Lake View the parking rows must stay clear. Concentrate comparisons on the surrounding banks. The finish bank has direct evidence on both sides of the visible break in coverage.

The original metre cache missed much of the southern station hillside. Local planes from the registered FY2019 LP files (`08MF7057`, `08MF7058`, `08MF9162`, `08NF0105`, `08NF0116`) require eight ground returns, local support within 0.48 m, plane residual up to 0.24 m, RMS up to 0.13 m and at least ten raised returns distributed across three sectors. Nagao reuses the start survey with a tighter 0.16 m limit. The laser evidence supports vegetation and terrain. Grass as the understory and its density are artistic choices.

Each oriented fan stays inside its aerial window. Its long axis follows the contour. The two exports exclude roots within 0.24 m of earlier layers, keep more than 2 m to the event and lay-by reserves after reach, and clear pavement by at least 0.82 m. Rechecking the exported transforms yielded 1,445,210 basal samples, 10–100 mm embedded and a maximum padded height of 177.10 mm. The Fuji test rejected 1,010 candidates. No remaining envelopes intersected the 100,609 protected rays. Receipts beside each JSONL record the exact identities. Both pairs reproduced byte for byte.

## Taller cover at the tolls

The v7 review (`621fc8b10124a9be`) includes the three low layers above and `tollbank/tollbank.jsonl`. This fourth layer contributes **164 Hakone and 272 Minami shrubs** drawn from the existing bamboo and coppice models. The spacing check used the v6 ticket `09f52ed1…` plus `v6/optional.jsonl` (`b3a40a11…`). It retained the normal civil profile. The models illustrate stand height and coverage. The survey does not establish species.

Each occupied square metre had at least five ground samples and six returns more than a metre above ground. Four supported cells were required within 1.45 m, including the root cell. The lower of the third-highest return and a local 80th percentile limits the tilted model height. The second estimate required twelve elevated returns across three or more quadrants within 0.93 m.

The 436 shrubs ranged from 1.44 to 3.05 m tall. All 20,928 stem samples passed across the three detail levels. Their padded envelopes cleared pavement by at least 2.96 m. No intersections occurred on 5,076 driver, 564 chase or 100,609 mountain and lake rays. The stream and receipt reproduced byte for byte.

## Parking material option

The separate local `parking/parking.json` describes **919.71 m²** of terrain for a viewer material change only. It does not move a vertex, change a binding, open a planting site or modify collision. Compare `parking/review.png` with `tollbank/service-plan.png` in the private growth-limits folder. The v7 views above predate this option.

| Mask | Lower-left outer corner EN (m) | Width × height | Slot 1 area and faces touched | Slot 12 area and faces touched |
| --- | --- | --- | --- | --- |
| `hakone.r8` | 45, −425 | 292 × 632 | 427.811 m², 1,809 | 16.400 m², 1,158 |
| `minami.r8` | 2991, −8144 | 380 × 600 | 475.496 m², 2,589 | 0 |

Use **only slots 1 and 12**. Read unsigned bytes at `floor((EN - origin_xy) / 0.10)`, column east and row north from zero. Outside the rectangle return zero. Use nearest sampling with no flip, wrap, filtering or mipmaps. Zero leaves the surface unchanged, 128 indicates asphalt and 255 indicates a visible white core. The raster extends across the pavement join, so using its entire area would overstate the change. The table uses native triangle intersections. All 412,544 centres matched their manifest rings.

- The FY2019 orthophotos show the two marked rows at Hakone (sheets `08MF7047`, `08MF7057`) and the stalls and aisle at Minami (`08NF0105`). Check timed 0.410 km approaching Hakone and 12.670 km approaching Minami. The 0.483 km camera is already past the Hakone rows.
- Each pixel lies fully inside the existing turnout hold, outside the low grass releases, with five ground returns within 1.2 m of its centre. The hold clips some outer stalls. Keep uncertain Hakone access, equipment, Minami rear edges and vehicle-obscured markings out. At 20 cm source resolution exact line widths remain unknown. Two visible Minami sections of 5.81 and 7.21 m have 173 bright neutral samples checked against both shoulders. They account for 1.73 m² of the slot 1 area.
- The manifest SHA-256 is `37976d80ac215c7d7b0fadb9b5eb0ffeb50fd24bfafbc00d49aa5558b0f35ea1`. It records both file digests, the frame, mesh, survey inputs, rings and stripe tests. A fresh generation matched all three files.

Both compressed viewer packets in the v8 trial (`2c655405f62a7bb3`) decoded to the original masks. Inspect [Hakone](http://127.0.0.1:8711/growth.html?m=409&yaw=-24&pitch=-16&height=6&mode=after&woods=1&fields=1&paving=1) and [Minami](http://127.0.0.1:8711/growth.html?m=12684&yaw=-34&pitch=-10&mode=after&woods=1&fields=1&paving=1) in the local preview. To avoid jagged lines at a shallow angle, the viewer evaluates the same white core as two square-ended strips. In the recorded forward-left basis, each stroke is offset 0.035 m toward its left normal with a half-width of 0.065 m. Both float32 and float64 reproduced every Minami pixel centre. The 12.684 km and 12.701 km captures show smooth lines with the occluded section still omitted.

All 1,216,033 proposal radii from ticket `4d27ae9a…` cleared both full raster footprints and the 27 protected event polygons. The closest gaps were 0.132 m at Hakone, 0.794 m at Minami and 0.048 m at the event reserves. All 26,632 retained sites also cleared using the existing spacing buffer for the earlier grass pilot. This horizontal test covers the registered placements only.

## Local replay

Use the locked environment and the private Detailed distribution, B43 intermediate and viewer data, event survey, growth sites, original masks, v3 ticket, mat kit and audit sightlines. The original WKB groups live under `.work/skyline/growth-limits/r1`. Generation writes to fresh private directories. Substitute unused review names on subsequent runs.

```powershell
uv run --frozen python -m integrations.growth_limits_source check-civil
uv run --frozen python -m integrations.growth_limits_check --folder .work/skyline/growth-limits/check-civil
uv run --frozen python -m integrations.growth_limits_selective check-lawns
uv run --frozen python -m integrations.growth_limits_selective_check --lawns .work/skyline/growth-limits/check-lawns/limits.npz
uv run --frozen python -m integrations.growth_limits_turf check-turf
uv run --frozen python -m integrations.growth_limits_lawn_sites check-sites
uv run --frozen python -m integrations.growth_limits_lawn check-lawn
uv run --frozen python -m integrations.growth_limits_tall_sites check-tall-sites
uv run --frozen python -m integrations.growth_limits_tall check-tall
uv run --frozen python -m integrations.growth_limits_parking check-parking
uv run --frozen python -m pytest -q (Get-ChildItem tests/test_growth_limits*.py).FullName
```

For lawns and shrubs also supply the v4 to v6 tickets, v6 optional spacing reference, observation archives, hedge models and sightline inputs. Compare the fresh site files with `lawn/sites.npz` (`b36881b1e9f5c53096b7eb6b03001b1aa09610f9ee7f582b89858643c4ec1536`) and `tollbank/sites.npz` (`991eac188b4ef62ec2211ec00062d510f99904c4a35508290d3b6dcc5779eb07`). The placement commands read those registered originals. On a clean private rebuild use the directory names `r1`, `selective`, `lawn` and `tollbank` for their respective generation commands. The parking option uses the original civil cache, Detailed distribution and survey independently of all planting files.

The civil replay checked 1,383,278 native faces across 30 slots, including collapsed projections, at 1 µm tolerance. Maximum registration discrepancy at the three anchors was 0.158 mm. All 17,491 centre samples were protected. The direct and cached decisions matched on 100,000 deterministic probes. A changed stage, mat, event plan, ray set or site order needs a fresh review.

Survey and guide credits follow [DATA_SOURCES.md](../DATA_SOURCES.md). Shizuoka Prefecture VIRTUAL SHIZUOKA FY2019 LP and Ortho via AIGID, processed by Touge under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). 出典：静岡県 VIRTUAL SHIZUOKA（静岡県3次元点群データ）を加工して作成。 Guide and mapped features © [OpenStreetMap contributors](https://www.openstreetmap.org/copyright), ODbL.
