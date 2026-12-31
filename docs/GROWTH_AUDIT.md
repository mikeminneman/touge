# Skyline roadside coverage and views

## What the review measures

The private Detailed 4.201 receipt anchors the comparison. Each proposal adds vegetation to the same six-file archived build. No part of this audit starts a game, edits a stage or moves the survey. The analysis measures physical reach and projected masks under stated assumptions. A drive remains necessary to judge native shading, streaming, culling, frame time and perceived density.

The route runs 14,006.401 guide metres including the start and finish approaches. Each side gets 64 samples at 0.25, 0.75, …, 31.75 m outward from the registered pavement edge every guide metre. The last interval contributes its actual remaining length to gap statistics. All 1,792,896 samples stay in every comparison. These are transect addresses. They can overlap at bends, and their counts cannot be read as area.

1. The control check matches the archived installation receipt, export 882, the original 21,782 grass transforms and the 4,850 existing stock positions. Mesh positions are recovered in local east, north and absolute survey elevation in metres. Stage IR uses east, absolute up and south. The horizontal reference is JGD2011 plane zone VIII, EPSG 6676. Original laser heights remain unadjusted.
2. An independent downward probe finds the highest packed near-ground triangle. Missing support, doubled surfaces, steep ground, roads, drainage, hardware, material boundaries, overlapping transects and event buffers remain visible. Survey and habitat uncertainty stay separate. Raw low, middle and high return counts can include structures. They do not identify plant species.
3. The fixed small-tuft reference uses a 20 cm radius, top 18 cm above ground and lower bound 12 cm below. It needs supported, aligned terrain, a mapped habitat, no legacy cut or hollow hold, r1 civil clearance and clear padded sightlines. This is a preliminary test of space for one hypothetical tuft. It does not establish a viable root or an obligation to plant. A narrower fitted plant may pass where this reference fails. Selective lawn exceptions never change the reference denominator.
4. Authored grass, hedge and mat placements receive exact orientation and nonuniform scale. A radial reach count covers the broadest near-model projection. A separate test requires a physical triangle above the ground and an alpha texel greater than 25/255 on the decoded BC3 atlas. The oriented 3D boxes of native stock plants provide a separate estimate. Empty corners and openings inside those boxes can overstate coverage. A tree canopy never fills a low-cover gap.
5. Every fifth station provides a forward camera. All 2,802 poses use a centreline eye 1.33 m up, a tangent five guide metres ahead where possible, 2.5° downward pitch relative to the road and an 81° horizontal field at 256 × 144. A CPU depth pass checks the packed road and structures against the authored masks. It uses approximate screen thresholds 0.105 and 0.043, a 100 m root cutoff, nearest base-mip alpha and no wind. It omits stock foliage silhouettes, actor meshes, fade transitions, game lighting and LOD bias. A blade projected across a distant road pixel can be ordinary perspective. Inspect that frame before inferring any lane intrusion.

The comparison preserves the same ground visibility bits for 0–25, 25–60 and 60–100 m. A sample can appear through several poses, so these bands overlap. Adjacent raster depth tolerance is 20 cm plus 3.8% of eye distance. The projection is a review aid and can miss subpixel gaps or long triangles near coarse sector boundaries.

## Reading the evidence

Private outputs are under `.work/skyline/growth-audit`. Open `<name>.json` for counts, the signed source grid, longest and sparse runs, and differences against the original control. A changed grid, lost original footprint or missing camera sample fails the comparison.

| Output inside the run folder | Interpretation |
| --- | --- |
| `intervals.csv` | Both sides at 10 m intervals. Edge bands 0–1, 1–4, 4–8, 8–16 and 16–32 m retain all misses. |
| `station-gaps.csv` | Exact contiguous guide ranges with no low radius, no authored mask or no screened candidate coverage. |
| `verge.csv` | Per-point coverage, civil reason, hard and soft distances and visibility through the first 4 m. |
| `drive.csv` | Per-frame visible terrain, authored blade pixels and pixels crossing the road projection. |
| `outer.csv` | Every fifth station, every second lateral metre from 32 to 320 m. Missing near-ground triangles remain unknown. The distant vista mesh is outside this coverage pass. |
| `index.csv`, `civil.csv`, `obstructions.csv` | The same zero-based input position joins failures to a unique plant, file and source line. Sightline IDs are also zero-based. |

`issues` ranks 25 m stretches by the number of exposed reference samples with neither low reach nor a projected mask. `supported_issues` first ranks those samples with at least three low or middle airborne returns. Links suggest a local viewer pose. They do not prove what will appear in the game. `potentially_dense` counts addresses touched by at least four custom reach discs, including plants with overlapping transparent parts.

The first metre shows why the measures matter. At 0.75 m offset V3 left 2,901 of 16,947 visible reference samples outside all low radii. V4 left 3,960. Yet direct opaque hits across the full strip rose from 1,466 to 7,606. The larger physical gaps and the stronger blade mask can both be real.

## Measured preview comparison

Each column below keeps the same 587,588 driver-visible reference samples. The first column measures reach. The second asks whether a vertical ray found an authored mask or intersected a stock low plant box above the ground. The third asks whether any forward view showed a custom blade in front of that sample. A leaf can cover a view while its root is elsewhere.

| Matched case | No low reach | No low mask or box | Never behind a projected blade |
| --- | ---: | ---: | ---: |
| Detailed control | 569,611 | 579,608 | 567,789 |
| V4 | 62,419 | 230,554 | 28,407 |
| V5 | 55,535 | 213,623 | 27,118 |
| V6 | 51,750 | 199,444 | 25,457 |
| V6 with held-screen option | 47,796 | 192,937 | 21,191 |

V6 has 1,135,542 proposed additions. All 301 signed turf roots use reviewed lawn openings. Every other layer keeps the original civil profile. Separate warnings remain for the 748 start plants and 3,216 Nagao lawn roots within the timing reserve, plus 39 start and 173 toll companion footprints. The hollow remains unresolved. A passing horizontal clearance test cannot resolve it.

The optional 25,317 roots all conflict with the original summit guard. Across 662,239 root–ray pairs, 57 eyes lacked an upward crossing of soil or vista. Each crossed the top side of the packed pavement. Every implicated eye therefore meets a front-facing surface at its exact position. Of the optional roots, 4,907 lack the stronger lateral and vertical margin on at least one ray. The full option remains a review candidate.

At Minami from timed 11,250 to 11,275, left, the authored opaque hits inside 8 m of the pavement rose from 88/416 for V6 to 320/416 with the option. The bank ahead is a different problem. At timed 11,325–11,355, 8–13 m left of the **centreline**, 246 of 286 reviewable samples lack an opaque mask. A hypothetical 25 cm high, 25 cm radius tuft satisfies all guards at 56 of those 246 locations. With the conditional front-face test that rises to 85. The 161 remaining sites intersect protected lake segments. Actual terrain fits and spacings still have to be verified.

## Protected views

Keep all 69,960 original Fuji tests and 30,649 prior clear Lake Ashi segments. The latter include the 30,116 sweep rays, 29 rays at the first opening and 504 at the last. Each independent test intersects the finite segment with an all-LOD cylinder at its true world height. The envelope includes a 15 mm tolerance, then an additional 25 cm on every side. The original Fuji guard conservatively tests height over a full diameter. The independent chord can be shorter. Differences stay flagged for review.

The separate summit study retains a 1.32 m driver eye and the original straight-ray curvature correction. It considers up to 5 km of foreground to avoid counting Fuji itself. Of the original eyes, 25,701 have an ascending crossing of the near terrain. Of those, 21,705 also have a shared span at least 5 m long, at least 6 m from the eye and at least 2 m above the nominal ray on parallel sweeps at 0, ±1 and ±2 m. Registering the separate vista surface adds 480 qualifying eyes. These are discrete lateral samples. A durable crossing beyond a proposed plant still allows that plant to change the foreground.

`summit/eyes.csv` retains every origin, first hit, slot, face and qualifying interval. `summit/held.csv` gives every original summit hold and every prior-screen comparison. `summit/scene.bin` contains 69,960 rows of four little-endian int32 values. They identify an intersected static slot, near-terrain slot, vista slot and potential original stock box index plus one. Zero means no intersection found in that column. The first three columns use double-sided triangle tests. A back face or empty stock box is uncertain. An open analytical ray is still subject to actor geometry, actual material masking, other camera positions and lighting.

The optional habitat audit writes `habitat-ids.csv` and `habitat-hits.csv` without changing the main case. The second file gives all implicated eye IDs, possible prior blockers and each LOD's ray result. Code 0 means no opaque hit, 1 means a nearest-texel hit and 2 additionally requires all nine adjacent texels and a 0.1% barycentric inset. `core_unscreened` requires code 2 on all three levels with no earlier possible blocker identified along the full tested scene segment. `conservative_no_front` counts full-diameter conflicts lacking an ascending crossing. None of these supplemental tests waives the original masks.

## Private replay

Run at the project root with the frozen Python environment, the local .NET 10 SDK, Node and the registered private review inputs. Keep the project, checks, previous previews, authored atlases and the original data registrations available. Each comparison takes a fresh output name. The control step refreshes the ignored source cache and control outputs.

```powershell
$env:OPENBLAS_NUM_THREADS = "1"
$env:OMP_NUM_THREADS = "1"
.work/tools/uv.exe run --frozen python -m integrations.growth_audit before
.work/tools/uv.exe run --frozen python -m integrations.growth_audit compare v4 .work/skyline/growth/v4/ticket.json 46e1fa549a96c4412da52f19b65bb3291c9611dc3f861490eed5796560c48dcc
.work/tools/uv.exe run --frozen python -m integrations.growth_audit compare v5 .work/skyline/growth/v5/ticket.json cb00bb6b2bd5e0e96e00c800b3037e1aa23fdd209b046769dd8cf438ed3c7b50
.work/tools/uv.exe run --frozen python -m integrations.growth_audit_summit
.work/tools/uv.exe run --frozen python -m integrations.growth_audit_habitat scene
.work/tools/uv.exe run --frozen python -m integrations.growth_audit_habitat inspect habitat .work/skyline/growth/habitat/thickets.jsonl 7eb38461e02d328ca38bae7f1410b9407594bbb256e44c356344e614fb609fe1 --base v4
.work/tools/uv.exe run --frozen python -m integrations.growth_audit_bend
.work/tools/uv.exe run --frozen python -m integrations.growth_audit_habitat inspect openings .work/skyline/growth/openings/thickets.jsonl 973f3809d0698a9006ac245be628ae293f81acb0a511fab2fee5d1898d257789 --base v5
.work/tools/uv.exe run --frozen python -m pytest -q tests/test_growth_audit.py tests/test_growth_audit_probe.py
```

Run the final matched pair independently. The supplement remains a separate file with all summit conflicts reported. The second camera pass checks the full control and main additions with the supplement added, preserving both prior comparisons.

```powershell
.work/tools/uv.exe run --frozen python -m integrations.growth_audit compare v6 .work/skyline/growth/v6/ticket.json 09f52ed1de5ce3ee866055116af43566683769a23f48e3cfaa5639a29ee97703
.work/tools/uv.exe run --frozen python -m integrations.growth_audit_habitat inspect v6-supplement .work/skyline/growth/v6/optional.jsonl b3a40a11eb254d409ca86746021e25e8bbcc8b9444ab53fef303b0daec80a72c --base v6
.work/tools/uv.exe run --frozen python -m integrations.growth_audit_habitat paired v6-paired --base v6 --study v6-supplement
.work/tools/uv.exe run --frozen python -m integrations.growth_audit_bend --bank v6-paired
```

The supplementary summit and scene binaries are reproducible using the original Detailed and first proposal registrations. Regenerate those before any later proposal stage that needs their hashes. The scene generator also intersects the packed pavement and writes `summit/road-cross.bin` separately. `conservative_no_road_or_ground` counts full-diameter contacts with neither an ascending ground or vista hit nor an upward-facing pavement intersection.

| Private registration | SHA-256 |
| --- | --- |
| Full view set `source/sight.bin` | `b420201b1f26008ec990d296f03a3d6c2f17cad0063a2c6404f36938b43a4c05` |
| Static blockers `summit/scene.bin` | `fb47c481f655090f3c351bc16a3014619d512cac2086d4516f97a84b073c8928` |
| Upward pavement `summit/road-cross.bin` | `7be5942e38be5b7e92f4eb8a07c0b506038b19d3863b116fe87d1947cf8b55c9` |

The full control uses the registered civil and hill view readers. Keep the local kit, trial files, survey data and extracted geometry outside version control. Source terms and original credits remain in [DATA_SOURCES.md](../DATA_SOURCES.md), including Shizuoka Prefecture's Virtual Shizuoka FY2019 survey via AIGID, Ministry of Environment habitat data and OpenStreetMap contributors. The vista follows the existing Mapzen and Copernicus Sentinel registrations. No new imagery or footage enters this audit.

## Driving visibility and the Minami comparison

V7 added 80,055 low tufts and 436 bushes to the strict planting. The earlier V6-paired interval scores helped select thin 10 m stretches. The 1 m stations and 0.5 m lateral spacing therefore measure progress on the selected areas. We repeated the footprint calculation at each quadrilateral's midpoint, about 0.5 m farther along the guide and 0.25 m farther outward. Both sides stay independent. Across every position on supported ground, V7 gained 4,952 opaque plant contacts in 1,783,145 original positions and 4,926 in 1,755,439 midpoint positions. The comparable gains of 0.278 and 0.281 percentage points address sampling alignment. The choice of stretches is still shared. Neither test verifies a different road.

### Optional planting in front of visible pavement

The instrumented projection reproduces all 2,802 neutral camera frames in both modes. Each frame must match the strict and paired pixel counts separately. A reported change needs pavement in the nearest static surface, no existing authored plant in front and an opaque texel on an additional plant nearer than the pavement. The receipt keeps every overlapping optional ID so removing one cannot expose an unreported second layer. Distance is the eye-to-pavement range in 3D. The lateral fraction interpolates the original left and right road edges. Crossing the left edge in projection does not prove a physical road incursion.

A second test traces to the actual road surface at timed distances of 5, 10, 15, 20 and every integer from 25 to 40 m ahead. Targets lie on the registered centre, halfway to each edge and 98% of the way to each edge. Each ray uses two-sided triangle tests and the neutral camera LOD and texture cutoff. The receiving surface has a 1 cm tolerance. Static terrain, furniture and closer pavement can block the target. A masked strict plant can also make a target unavailable before optional planting. Of 279,600 queries, 270,506 reached previously visible asphalt. Another 164 had no packed pavement target. They remain unresolved. The forward camera, tested poses and registered authored models limit both results. Stock vegetation silhouettes, driver movement, game materials, wind and atmospheric effects can change the real view.

- In `road-visibility/<case>/`, `blockers.csv` keeps pixel hits with one-based optional source rows. `lines.csv` gives exact tests and zero-based optional row indices. Status 1 is a retained visible target and 2 identifies a previously visible target now hidden. Status 0 has no surface. Negative status records an existing obstruction or a target outside the camera.
- `screen30.csv` lists additional pixel occluders through 30 m of eye range. The historic `screen40.csv` extends the explicit road-line test to 40 m of timed travel and retains those 30 m pixel checks. `combined40.csv` extends **both** tests to 40 m, matching V8. The two distances differ on bends.
- V7 optional lost 224 previously clear pixels within 30 m, including 5 closer than 25 m. It also lost 408 exact targets through 40 m. V8 withheld the union of 254 IDs from the two 40 m checks and the 6,126 weak summit IDs. With 44 shared IDs, 6,336 were withheld. The V8 replay lost zero tested contacts through 40 m. Its nearest changed pavement pixel was 40.012 m from the eye.

### A separate Minami option

For the left bank from timed 11,250 to 11,275 m, consider only original optional footprints that touch the first 16 m outside the pavement, after removing the full 40 m road list. Of these 409 candidates, 404 have at least one contact with an eye failing the earlier 2 m summit margin. The 113 weaker eyes are numbered 57,670–57,782. At centre, 92 rays cross rising near terrain and 21 cross pavement. A single crest carries the road. No separate vista crossing was established within the 5 km test. While the crest lies on the ray towards Fuji, a foreground shrub may be closer than that crest.

The additional experiment shifts each protected line laterally every 25 cm from −2 to +2 m, keeping its direction and height convention. These are parallel rays. They do not re-fit a camera to a lane or change the original summit test. All 1,921 lines at the 113 weak eyes have an actual upward intersection on the combined ground and pavement. The smallest common uninterrupted length above the original sight line is 13.95 m. Raise the entire line by 25 cm and the minimum drops to 7.68 m.

The **local comparison only** requires a front ascent at 50 cm above the original line and at least 10 continuous metres above it, with a shared distance interval across all 17 offsets. No gap larger than one micrometre may be bridged. Every implicated eye must qualify. 350 candidates pass, including 5 already in V8. The 345 remaining IDs are in `crown-screen/option.csv` with digest `6126e0da453613f31ae351bb106b5853536c02dbdebd2dfded0b3fa423a83141`. They remain flagged under the original summit rule. This threshold was chosen after examining the crest. It has no general status and does not authorise planting anywhere else.

### Replaying the later private checks

Use the original control, summit, scene and V6 checks above first. These commands assume registered private input tickets and JSONL files already exist. Run in a fresh audit output tree, preserving archived comparisons. V8 and V9 keep the V7 strict ticket.

```powershell
.work/tools/uv.exe run --frozen python -m integrations.growth_audit compare v7 .work/skyline/growth/v7/ticket.json 4d27ae9a5d77be16b482e88c717b2b88eb320d690d6305eba2df12ab4bbef95a
.work/tools/uv.exe run --frozen python -m integrations.growth_audit_habitat inspect v7-supplement .work/skyline/growth/v7/optional.jsonl 0b3fa7bd8ba365bee39d4a16c904a7421aebcd86401092c6abd7914d67e711a5 --base v7
.work/tools/uv.exe run --frozen python -m integrations.growth_audit_habitat paired v7-paired --base v7 --study v7-supplement
.work/tools/uv.exe run --frozen python -m integrations.growth_audit_interleave interleaved v6 v7 v6-paired v7-paired
.work/tools/uv.exe run --frozen python -m integrations.growth_audit_road v7 --base v7 --study v7-supplement --paired v7-paired
.work/tools/uv.exe run --frozen python -m integrations.growth_audit_habitat inspect v8-supplement .work/skyline/growth/v8/optional.jsonl 88d237fdfe796b7fd4761e994fb46b4caff051bdb835e0b2287e8105a8507822 --base v7
.work/tools/uv.exe run --frozen python -m integrations.growth_audit_habitat paired v8-paired --base v7 --study v8-supplement
.work/tools/uv.exe run --frozen python -m integrations.growth_audit_road v8 --base v7 --study v8-supplement --paired v8-paired
.work/tools/uv.exe run --frozen python -m integrations.growth_audit_crown crown-screen
.work/tools/uv.exe run --frozen python -m integrations.growth_audit_habitat inspect v9-supplement .work/skyline/growth/v9/optional.jsonl ab31f7d0393eb59d4012744a12cfbd486a40f816c36699f7f81b7d72573ee68a --base v7
.work/tools/uv.exe run --frozen python -m integrations.growth_audit_habitat paired v9-paired --base v7 --study v9-supplement
.work/tools/uv.exe run --frozen python -m integrations.growth_audit_road v9 --base v7 --study v9-supplement --paired v9-paired
.work/tools/uv.exe run --frozen python -m pytest -q tests/test_growth_audit.py tests/test_growth_audit_probe.py tests/test_growth_audit_crown.py tests/test_growth_audit_road.py
```
