# Skyline roadside contacts and stone study

Three local visual comparisons for Detailed V9 `bceeb93f22d4a11d`. Keep the original as the control. The 1.35 km plinth and the 13 km stone are independent. The soil option already contains the registered plinth and must take its place in the viewer. No route overrides, source meshes, drive geometry, collision, installed assets or game packages change here. No native drive or real-world structural design is certified.

## What to compare

All distances in the viewer are metres from the timed start. For left views use lateral −1.45 m, height 1.40 m, yaw −31°, pitch −7° and 94° horizontal field of view. Review both ends and the close approaches.

| Option | Timed start to end | V9 keys | Parts | Visual finding |
| --- | --- | --- | --- | --- |
| `plinth_hypothesis` | 1340.881–1430.053 | `-1_-10`, `0_-10` | 30, 32, 33 | Stronger continuous base at 1350 and 1410. Soil wedges remain. The old crown is fixed. |
| `toe_hypothesis` | Same wall | Same two keys | Plinth plus soil 1, 13 and 12 in the negative-east cell | Local earth cut. Check the driver view against the plinth first. Visual and collision terrain can differ by an additional 350 mm. |
| `stone_hypothesis` | 13064.510–13075.017 and 13141.576–13157.041 | `25_-66` | 30 replaces 31 and 34 | Better match for the stepped cut. Abrupt ends, dark joints and triangular banks warrant review, especially at 13065. |

The lead owns viewer bindings, workboard and selection. Filenames, hashes, report links and the new cell metadata are in the private index for each option. Install both halves of a two-cell option together. Confirm the original SHA for each, including when swapping between the plinth and its soil variant. Always start from V9. Reject a stale key, an incomplete pair, or a different frame. Do not stack two edits to the same key.

| Under `.work/skyline/lab/civil-edge/` | SHA-256 of index | Compressed replacements in bytes |
| --- | --- | ---: |
| `index.json` | `1833f2c7c00110e2c19a2c67579cee087810ac4e94c9cd8afa036b81559ba46e` | 374156 + 382496 |
| `stone/index.json` | `f490c96f63fbb55b0203eb4960d1a6e9e7891950c8859c361a055b54a27133f5` | 748708 |
| `toe/index.json` | `fa4fc39ee3be53508ef182aa2c094083a7d5a1b8a890e7d672da0fc328036a61` | 374302 + 382535 |

## What the control actually contains

The frame is B43 `a4d5ebe7fbf8424ccc68`. Positions use local east, north, up in metres. Add (43072.8238889594, −82134.17447920142, 907.9273217012517) for EPSG 6676 easting and northing plus original LAS elevation. V9 uses 128 m cells and 28 byte vertices. The renderer partitions by triangle centroids. The plinth and earth variants retain original ownership and check shared copies, including where the wall crosses local east zero.

Match each ordered strip to the placed IR objects and the actual Detailed material streams with a 1 mm registration gate. Clip continuous edges to every intersected terrain triangle in plan. Solve for sign changes and lengths using the linear difference between the strand and that triangle. Check both rims and centre height of the posts. For a sloped panel, evaluate the full projected intersections with the ground, including extrema inside the face. Run a separate collision survey. The counts describe contact, irrespective of occlusion from a particular camera.

| Condition | Display | Collision |
| --- | ---: | ---: |
| Runs with low cable contact out of 232 | 9 | 9 |
| Runs with some top strand buried | 8 | 8 |
| Low edge below ground, m | 155.079 | 155.093 |
| Entire lowest strand below ground, m | 148.059 | 148.229 |
| Entire highest strand below ground, m | 13.660 | 13.123 |
| Buried post centres out of 1426 | 1 | 1 |
| Some daylight at post foot | 11 | 9 |
| Buried wall lips out of 17 | 16 | 16 |
| Exposed lower wall edges | 11 | 11 |

The four bands span 6001 longitudinal intervals per band. There are 48 runs, four post rims and two wall lips with ambiguous display coverage along at least one tested edge. Zero such cases occurred on the collision mesh. Treat these observations as flagged. Coverage flags can overlap the contact counts. Suppressions and unresolved features were not silently counted as good geometry.

* `survey.json` records placement statuses and exact ranges for each observed strip. Six manual suppressions remain. The 219 unplaced entries comprise 203 review only, 14 ground disagreements, one height hold and one pavement clearance hold.
* The 249 registered runs and walls include 163 observed clear, 45 on coverage hold, 32 on geometry hold, five protected, two needing cut review, one rejected height test and one eligible plinth study. The separate stone alternative leaves those decisions intact.

## Original route, independent visual check

The ordinary player was used as a viewing reference only. No frame, video, audio, texture, model or map was taken from either recording. Timing follows the player. Both recordings contain cuts. Chainages are provisional associations from direction, bend order, gradient and the toll transition. No calibrated station, wall height or exact endpoint comes from film.

* [Hakone – Ashinoko Skyline Ride](https://www.youtube.com/watch?v=CvvTgq8tEio&t=2358s), Japan Riding, Food and Sightseeing, 2 November 2026. The 38:38 apron has worn markings and a hedge. An edited gate transition around 38:48 leads to a broad paved area with vehicles on the left at 38:53, cones and a dark margin. After uphill shade and the crest, a downhill easing left at 39:13 precedes a dark, rough low retaining face on the left around **39:18–39:23**. Narrow turf, moss and tall clipped shrubs sit above it. Broken white centre, faint or absent left edge stripe and a narrow dark foot are visible. Repeated white wire posts cannot be confirmed. A shallow channel follows near 39:28. Red transverse bars in the camera lane at 39:33–39:38 precede the left hairpin, white centre hatching, bars on both lanes, bright outer beam and chevrons near 39:43.
* [Earlier climb in the same recording](https://www.youtube.com/watch?v=CvvTgq8tEio&t=1680s). Paired 40 and restriction signs near 27:00, pale turnout on the right at 27:10, then a gravel pullout opposite a mossy two-level cut with fencing by 27:30. Left bend with red bars, beam and mirror around 27:35–27:40. Short right near 27:50, steep rise around 27:55–28:05. At **28:00** there appears to be a rough low left edge, dark drain, leaf litter and a narrow verge opposite rounded shrubs. The next reversal leads to another barred curve at 28:25. A paved overlook appears on the right by 29:20 and open drainage on the left around 29:30. The rising straight is a plausible match to the 5700 camera. Nearby curves are similar. No unique correspondence to wire 817233 is established.
* [Reverse drive](https://www.youtube.com/watch?v=-RjLzUkIUUE&t=38s), Γちゃんねる, “γちゃんとブツブツ 〜 KTM試乗会@箱根の帰り道 その2 芦ノ湖スカイライン編”, 15 May 2015. Hatching and bars at 0:38 and the right-side parking in reverse around 0:48 corroborate the sequence. The edit skips the wall.
* These are the project's previously identified [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) drives. Surface, sign and parking hints are observations only. No placement inferred solely from the sequence.

## Cut evidence and the excluded 5700 trial

The laser comparison uses FY2019 ground class 2, with signed lateral distance increasing towards the bank. Sample the two bands 5–15 cm from each original line. The paired statistic compares medians within one-metre stretches with data on both sides. See `cut/evidence.json` and the local plot `cut/cross-sections.png`.

| Trace | Timed metres | Step, m | Paired bins and median, m | Eligible vertices with support | Held-out p90 absolute error before → after, mm |
| --- | --- | ---: | --- | ---: | --- |
| 817233 | 5671.927–5703.769 | 0.503 | 11, 0.473 | 1 | 279 → 279 |
| 202817 | 13064.510–13075.017 | 1.438 | 10, 1.423 | 32 | 793 → 780 |
| 279978 | 13141.576–13157.041 | 1.110 | 13, 1.115 | 9 | 537 → 528 |

The diagnostic holds out every fourth half-metre bin, requires three supporting observations and limits vertical change to 350 mm. It freezes the border, civil surfaces and plant envelopes with a 35 mm margin. Releasing all but the root centres did not resolve the correspondence. Direct local triangulation of the ground returns still permits top-strand burial near 345, 112 and 911 mm. No edit to any of these three terrain sites follows from that comparison.

At 5700 use yaw −16° and pitch −6°. The top band disappears by up to 246 mm, and the low edge meets the terrain over roughly 25.46 m. A fixed-plan, tensioned cable test needed 588 mm of lift for 105 mm minimum clearance. Within 100 mm in plan and 120 mm vertically, 159 class 1 returns in 31 metre bins sit near the original top height. Zero support the raised one. These returns cannot identify a particular steel wire. A separate stone fit fails the local two-sided step test. Keep the original, with the burial unresolved. No raised steel is in any output.

## How the proposals work

### Plinth

The original lip is buried by up to 119 mm over 2.02 m and its lower edge shows daylight up to 136 mm over 2.85 m. Keep all original crown knots and joints. Pull the front out 56–165 mm with a tapered plan adjustment around nearby plants, use a 95 mm return and carry the front down 1.10 m. Limit changes in longitudinal grade by a linear programme. Recheck both rounded windings of every section. The original crown remains locally uneven.

The nearest panel or sill to ground is 37 mm, and at least 340 mm of the base remains seated on both checked surfaces. The horizontal separations include 345 mm to the edge, 395 mm to the deck and 222 mm to the nearest delineator. There are 177 block quads, 44 end quads and 354 lip and sill quads changed. Check all 178 longitudinal joints, 12 cross-cell copies and unchanged faces sharing a material. All original indices, slots and unrelated streams remain.

### Soil immediately below the plinth

Inspect the 82.42 m projected front separately from timed chainage. Around 68.23 m of the front is in dirt slot 13. Within 100 mm behind it, the old ground is a median 107 mm high relative to class 2, with p90 of 321 mm. No constructed gutter can be identified at this site. Infer no width, trough or invert.

For a drainage check, compare overlapping 3 m windows at 1 m intervals. At each of six offsets 0.05–0.55 m towards the road, compare the central 110 mm strip with strips centred 140 mm to either side. Require four ground returns per strip. Only seven of 474 supported comparisons were 30 mm or more below both neighbours, with at most two consecutive windows on any alignment. This weak evidence cannot rule out a narrow, covered or obstructed drain. The threshold is a local diagnostic only. The profile in `toe/profile.png` plots the full wall intersection and individual points within 80 mm of its face.

Use original XY knots. Lower only locally high soil supported by neighbouring ground returns. Reserve one in four consecutive 0.50 m bins. Bound cuts by the local 60th percentile plus 15 mm, the measured sample constraints, the 350 mm cap and slope inequalities in 24 directions. Freeze all 676 local border vertices. Freeze faces intersecting every plant envelope plus 35 mm, other civil items and the actual pavement contacts. The 412 local plant envelopes include the original and optional V9 populations and registered section additions. Restore every changed vertex wherever the cell or material split copied it. Keep UV, colour, material and indices literal. Recompute normals only at moved vertices.

* 198 distinct ground vertices and 590 copies affect 311 faces in slot 1, 12 in slot 12 and 391 in slot 13. They meet 39.285 m of the front. The closest touched face is 35.19 mm beyond the nearest envelope. Median cut 91 mm, maximum 350 mm. The remaining spans include protected or poorly supported peaks.
* Deck, road and paint have zero projected displacement. Shared vertices are fixed. Tiny projected edge overlaps from the original float positions give at most 0.0224 mm of downward soil movement beneath the edge. No new material, triangles, pavement holes or upward movement.
* Of 688 held-out points in the 0.55 m search on each side, 69 are outside the soil surface beyond the editable band. All 214 in the 160 mm central band have coverage. Their median absolute error falls from 83 to 64 mm and p90 from 301 to 211 mm. Across all 619 supported test points the p90 falls from 363 to 301 mm. Median within-span variation along the plinth falls from 97 to 66 mm. The largest remaining variation is 428 mm.
* The touched slope p90 increases from 66.3° to 68.0°, while the steepest falls from 75.7° to 74.0°. At least 340 mm of base remains buried. The original collision and its potential visual discrepancy are retained. Use paired views to judge this tradeoff.

### Stone

For each southern run independently, resample along the original alignment at spacing no greater than 0.50 m. Apply a smooth plan fit. Determine the lower and upper lines from the laser medians on the road and bank sides within 1.50 m along the wall. Require a local split above 0.40 m with support on both sides. Reject any smooth reference departing over 120 mm from the step estimate or 25 mm from the initial line. The two reference fits miss the step estimate by at most 92 and 44 mm. The graded upper reference follows the high breakline to 65 and 50 mm. Peak longitudinal grades are about 11.1% and 10.3%.

The visible facing is an artistic choice. The first ends 200 mm below that upper reference and sits 30 mm farther roadward, leaving the upper bank visible. Its shallow back ends 15 mm beyond the shifted line. The second follows the graded upper reference. The back tapers around plant envelopes. Both have closed ends and a buried lower return. Individual irregular relief stones use sealed, bevelled geometry, a deterministic local Voronoi pattern and patches of the existing slot 30 stone material. The study adds no texture or new slot. The thin backs, course pattern, individual stones, exact span limits and masonry type are unverified. Do not infer wall thickness, structural capacity or current road conditions. The wider step seems to continue between these traces, but a preliminary extension encountered over 100 plant envelopes. Keep the intervening bank untouched.

| Run | Cable quads in 31 | Post quads in 34 | New stone triangles | Stones | Minimum horizontal gap to 40 m sight corridor | Plant margin |
| --- | --- | --- | ---: | ---: | ---: | ---: |
| 202817 | [8, 80) | [24, 64) | 2628 | 126 | 447 mm | 31.4 mm |
| 279978 | [80, 204) | [64, 120) | 3994 | 189 | 889 mm | 30.6 mm |

The source ranges are half open in the original Detailed streams. Match the complete trailing V9 bytes including indices and both windings. Retain the first 1024984 bytes of slots 1, 2, 3, 5, 6, 11, 12 and 13 verbatim. Replace 1168 triangles with 6622 in slot 30, a net increase of 5454. No partial suppression. All new vertices lie inside the single designated cell.

The minimum top clearance above the two contact surfaces is 8.5 mm for the first and 42.3 mm for the second. At least 217 mm and 362 mm of base are below ground respectively. The closest deck is over 608 mm away and the closest marking over 963 mm. Tests use the serialized float32 surfaces.

The padded ray check uses the offset between the entire triangle and each finite segment. Clip the triangle–segment product by the vertical tolerance before finding minimum horizontal separation. The original cables meet the 250 mm margin on 38 and 18 rays. The initial full-height candidate encroached on 39 at the first site. The lowered variant clears all 69960 summit, 30649 lake and 5640 toll checks at 255 mm. No extra view exceptions. Check 40 timed metres in both directions between both driver offsets and the full deck width using pairs of adjacent axis intervals.

A CPU depth comparison samples 491 × 276 pixel centres at timed 13050, 13065, 13100, 13130 and 13150, plus reverse views at 13083 and 13165 from the other lane. Test near-plane clipping, the old and proposed faces and the surrounding opaque scene separately. No sampled road, paint, delineator or edge was newly hidden. This check omits vegetation and transparency. The lead's `stone1` and `stone1r` pairs confirm the missing wire intersections. In the close view the dark joints look too regular and the existing terrain still forms triangular peaks against the face. The second span reads better. Keep these limitations visible in the comparison.

## Reproduce locally

Requires the specific Detailed B43 export, private V9 controls, source survey, placement layers and prior checks on this workstation. Keep all generated files under `.work`. For a registered review use the last check alone. Rebuild in a separate matching workspace to preserve an active comparison.

```powershell
uv run --frozen python -B -m integrations.sky_civil_edge
uv run --frozen python -B -m integrations.sky_civil_edge_check
uv run --frozen python -B -m integrations.sky_civil_edge_ground
uv run --frozen python -B -m integrations.sky_civil_edge_chart
uv run --frozen python -B -m integrations.sky_civil_edge_stone
uv run --frozen python -B -m integrations.sky_civil_edge_toe
uv run --frozen python -B -m integrations.sky_civil_edge_verify
uv run --frozen python -B -m integrations.sky_civil_edge_toe_chart
uv run --frozen pytest -q tests/test_sky_civil_edge.py tests/test_sky_civil_edge_stone.py tests/test_sky_civil_edge_toe.py
```

The final check reads the packets independently, compares paired copies against original geometry, rechecks protected sightlines and replays the seven cameras. The focused tests use no private data. They cover incomplete and overlapping coverage, missed interior peaks, failed grades, stale source ranges and indices, seam tampering, invalid steps, float contact, open stone edges, grazing rays, root holds and illegal soil changes.

Original survey and data terms follow [DATA_SOURCES.md](../DATA_SOURCES.md). Shizuoka Prefecture VIRTUAL SHIZUOKA FY2019 LP Ground via AIGID, processed by Touge under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). 出典：静岡県 VIRTUAL SHIZUOKA（静岡県3次元点群データ）を加工して作成。 Guide and map data © [OpenStreetMap contributors](https://www.openstreetmap.org/copyright), ODbL. The environment check retains the registered Japanese Ministry of the Environment vegetation study.
