# Read the roadside survey

The [detector](../src/touge/roadside.py) finds repeated raised returns and steep planar ground beside a fitted road. A rail-shaped return could be a fence. A steep face could be a cut through rock. Keep those alternatives open until independent evidence supports a stronger claim.

## Reproduce a section

1. Run `uv run --frozen touge generate --project hakone --site`. The project needs a fitted profile with refined widths. Start with [the import guide](IMPORT.md) for a different road.
2. Inspect [the local map](http://127.0.0.1:8711/scenery.html). Use the class filter to compare the two kinds of line, their station limits and confidence. Check the same stations in [width review](http://127.0.0.1:8711/width.html?s=615&source=residual).
3. Record unresolved locations and references in [section notes](SECTIONS.md). For a persistent decision use the full detection ID as a key in [the scenery overrides file](SCENERY.md#correct-one-item). Use `skip` to suppress an object, or a supported replacement asset or geometry to correct it. Preserve all other IDs. Regenerate and check unmatched overrides.
4. Inspect the [private stage adapter](ROADSIDE_IR.md) separately. A candidate can pass the geographic tests and still be excluded at placement.

The raw observation file is `data/processed/PROJECT/roadside.geojson`. Each feature starts with `lp/roadside/` followed by the ordered survey frame, class, side and onset station in millimetres. Inferred rails insert `inferred/` before the onset, so their keys cannot overwrite an observation. Changes to the frame or onset invalidate the old key. Check for changed endpoints when reviewing an existing override. The resolved inventory is `scenery.geojson` beside the raw file. Editing the generated files does not persist.

The detector uses original [Virtual Shizuoka FY2019 LP](../DATA_SOURCES.md) returns with the same withheld XY locations as the road fit. It searches within 10 m of the forward survey stripe. Coordinates in the calculation are projected **east, north in EPSG:6676**, then original LAS elevation in metres. Each GeoJSON line stores **longitude, latitude, survey Z** at the beam's projected base or the wall's road-facing toe. The third ordinate retains the source vertical reference. Treat it as a survey attribute, since an ellipsoidal height conversion has not been established.

## How to interpret the evidence

| Observation | Selection test | Remaining uncertainty |
| --- | --- | --- |
| Possible guardrail | The [margin method](MARGINS.md) checks for a narrow repeated concentration of raised returns outside the paint search origin. Estimate height with at least four local ground returns and two raised returns within 24 cm laterally and 1.75 m along the trace. Require at least 35 cm separation. | The measured height is the mean elevation of the raised concentration above local ground. Airborne LiDAR cannot reliably resolve individual thin cables, post positions or the rail profile. |
| Possible retaining wall | Average class 2 heights in 15 cm transverse bins over ±1 m along the road. Refer heights to the actual pavement edge, including grade, banking and crown. Fit a line over six bins with at least five occupied. Require a slope between 1.05 and 4.8 vertical metres per horizontal metre, RMS residual below 13 cm, a low toe outside the edge within 3.5 m and observed rise of at least 1.05 m. | Sparse or occluded scans can miss a crest. A fitted line does not identify masonry or a construction date. Near-vertical walls with no sampled upper surface may be absent. |
| Possible graded bank | Keep shallower regular cuts as observations. Exclude from the automatic wall preview if the median slope is below 1.8, slope interquartile range exceeds 0.48 or median profile RMS exceeds 8.5 cm. | A smooth grass bank, reinforced face and retaining wall can have similar profiles. Review transitions at the ends. |

At a wall, extrapolate the fitted face inward to the nearby low ground to estimate its toe. Follow observed heights up to 3.5 m outward and stop at two successive absent bins or deviations above 27 cm beyond the initial rise. The highest supported elevation estimates the local height. `batter` is horizontal setback per metre of rise, away from the road. A value of 0.4 means a 2.5 m rise in a horizontal metre.

Trace each side independently. Distances follow the forward stripe even for reverse export. In the first pass, split a trace across gaps over 2.6 m or lateral jumps over 20 cm plus 23% of station separation. Require four supported stations spanning at least four metres. Short gaps between vertices remain linear interpolations. `stations_m` and `heights_m` preserve the supported sample locations and estimated local heights. Medians over nearby samples reduce isolated scatter in structure paths and heights. No road vertices, width flags or original survey returns change.

`width_m` here is plan length along the line. `depth_m` is a procedural thickness. `height_m` is the median of the height estimates. `heading_deg` follows the first segment clockwise from projected north. Confidence is an uncalibrated ranking based on coverage and either run length or face steepness and fit. For this first pass, `preview` is false if less than 60% of the rows are supported, if minimum clearance from the fitted pavement is below 25 cm, for self-intersections and for the wall conflicts above. Inspect `conflicts`, `unsupported_rows`, `max_spacing_m` and `flagged_width_rows` before accepting a line. Interpolated clearance at survey stations is an early check. Final geometry needs a separate clearance check between stations.

## Recover thin barriers between dense traces

The second pass is a separate hypothesis. It preserves every `raised_return_trace` line and excludes its entire interval from the new search, including lines awaiting clearance review. A candidate with `method=raised_return_continuation` and `inferred=true` can extend a dense trace, connect two traces or follow repeated sparse returns on its own.

1. Look for individual non-ground echoes 48–95 cm above the extrapolated road profile, from 10 cm inside the estimated stripe to 1.8 m beyond it. A stripe can be uncertain in exactly these areas. Use 10 cm lateral bins and a 1.75 m window each way along the survey. Require four near-ground returns in the central five bins, mean floor offset under 28 cm and rise above that floor of 40–95 cm.
2. Reject diffuse and tall clusters. At least 60% of the elevated returns in eleven bins must fall in the central five. In the central three bins the number of higher returns up to 2.5 m must be at most half the central five-bin count of eligible echoes. Choose one qualifying echo at each station, preferring the nearer band. Neighbouring returns alone cannot create a strike.
3. Break at separations above 5.1 m or sideways changes above 18 cm plus 13% of station separation, capped at 65 cm. Reject height standard deviation above 12 cm. Include the two ends of every dense trace as potential anchors. Anchors do not count as new evidence.

| Touching dense traces | Minimum direct echo rows | Minimum length along stripe |
| --- | ---: | ---: |
| Both ends | 2 | 2.6 m |
| One end | 3 | 4 m |
| Neither end | 6 | 8 m |

The geographic line follows the road frame at each station, interpolating lateral distance, base height relative to grade and barrier height. Shared endpoints reuse the dense observation's location, height and outward direction. Read `echo_stations_m` for direct evidence. The denser `stations_m` array includes interpolations. `support_fraction` counts direct echo rows divided by all stations, excluding anchors from the numerator. `max_spacing_m` reports the largest separation between supporting rows or endpoints before interpolation. Confidence starts at 0.20 and adds 0.15 times that fraction and 0.05 per anchor. This low ranking reflects uncertain continuity. Short real openings can still be missed, and a fence can resemble a rail.

The `anchor_ids` list records nearby observations. Each span has its own correction key. To preserve a known opening, suppress the applicable inferred span or supply corrected geometry. A skipped dense trace remains excluded from the search on regeneration. Check adjoining spans separately if the opening extends beyond the corrected line.

## Pavement conflicts

Each rail includes per-vertex `outward` unit vectors in projected east, north order and signed `margin_m` distances from the estimated pavement. Negative values place the line inside the fitted surface. When pavement clearance is the only conflict, `preview=false` and `partial_preview=true` let the private adapter check portions independently. The adapter can use an explicit route choice to displace visual geometry outward by at most 70 cm. This adjustment is unavailable for manual edits. Inspect the [placement report](ROADSIDE_IR.md) to see where the private build differs from the geographic trace. Neither the survey coordinates nor the collision surface change.

## Hakone pilot observations

| Survey class | Runs | Clear on the entire line | Approximate plan length of clear lines |
| --- | ---: | ---: | ---: |
| Dense raised trace on the right | 20 | 16 | 215.3 m |
| Inferred span on the right | 23 | 12 | 174.3 m |
| Steep or graded face on the left | 17 | 4 | 215.0 m |

The first pass locates 291.12 m of raised traces, including the four that failed clearance in Drive 03. The 16 clear dense traces contain 49 intervening rows without local support. Their longest spacing between supported vertices is 2.51 m. The four eligible walls have six intervening rows without support. Their measured cross-sections are substantially steeper than many adjoining cuts. Thirteen other face candidates are possible graded banks, one also too close.

The second pass proposes 342.46 m from 264 direct echo rows. Ten spans have two anchors, twelve have one and one has none. The largest separation is 5.03 m. Confidence ranges from 0.270 to 0.421. Eleven inferred spans have pavement conflicts, including the [bend near 310 m](http://127.0.0.1:8711/width.html?s=310&source=residual), where the inferred line reaches roughly 32 cm inside the collision surface. This calls for a shoulder review.

Several openings remain on the timed section. The survey has no accepted trace across 159–201, 265–284, 326–334, 389–420, 502–540, 597–603 and 612–641 m. These intervals may contain genuine access gaps, unsampled cables or vegetation. Treat them as unknown. Compare against a registered drive before adding anything. These are forward survey stations measured from the start of the approach. The [local review](http://127.0.0.1:8711/roadside.html) uses the final rendered geometry for drive coverage.

| Forward station range, m | Median estimated rise, m | Estimated batter |
| --- | ---: | ---: |
| 0.00–29.26 | 1.90 | 0.420 |
| 100.85–199.04 | 4.52 | 0.408 |
| 480.77–537.25 | 3.41 | 0.412 |
| 603.42–637.43 | 2.54 | 0.391 |

In the [uphill Hakone footage](https://www.youtube.com/watch?v=0tRaf0sMR3g&t=980s), pale posts with darker parallel cables and [sloping patterned faces](https://www.youtube.com/watch?v=0tRaf0sMR3g&t=998s) are useful visual references. They help choose provisional styles. No frame is registered precisely enough here to infer an endpoint or dimensions. The adjoining Ashinoko Skyline has its own barriers and walls. The detector applies no route-specific construction style and ingests no footage.

Run `uv run --frozen pytest -q tests/test_roadside.py tests/test_margins.py tests/test_scenery.py` for mirrored synthetic terrain, signed crossfall, matching seams, true gaps, repeated sparse echoes, rejected tall vegetation, clearance conflicts between strikes, holdout isolation and correction replay.
