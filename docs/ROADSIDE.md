# Read the roadside survey

The [detector](../src/touge/roadside.py) finds repeated raised returns and steep planar ground beside a fitted road. A rail-shaped return could be a fence. A steep face could be a cut through rock. Keep those alternatives open until independent evidence supports a stronger claim.

## Reproduce a section

1. Run `uv run --frozen touge generate --project hakone --site`. The project needs a fitted profile with refined widths. Start with [the import guide](IMPORT.md) for a different road.
2. Inspect [the local map](http://127.0.0.1:8711/scenery.html). Use the class filter to compare the two kinds of line, their station limits and confidence. Check the same stations in [width review](http://127.0.0.1:8711/width.html?s=615&source=residual).
3. Record unresolved locations and references in [section notes](SECTIONS.md). For a persistent decision use the full detection ID as a key in [the scenery overrides file](SCENERY.md#correct-one-item). Use `skip` to suppress an object, or a supported replacement asset or geometry to correct it. Preserve all other IDs. Regenerate and check unmatched overrides.
4. Inspect the [private stage adapter](ROADSIDE_IR.md) separately. A candidate can pass the geographic tests and still be excluded at placement.

The raw observation file is `data/processed/PROJECT/roadside.geojson`. Each feature starts with `lp/roadside/` followed by the ordered survey frame, class, side and onset station in millimetres. Changes to the frame or onset invalidate the old key. Check for changed endpoints when reviewing an existing override. The resolved inventory is `scenery.geojson` beside the raw file. Editing the generated files does not persist.

The detector uses original [Virtual Shizuoka FY2019 LP](../DATA_SOURCES.md) returns with the same withheld XY locations as the road fit. It searches within 10 m of the forward survey stripe. Coordinates in the calculation are projected **east, north in EPSG:6676**, then original LAS elevation in metres. Each GeoJSON line stores **longitude, latitude, survey Z** at the beam's projected base or the wall's road-facing toe. The third ordinate retains the source vertical reference. Treat it as a survey attribute, since an ellipsoidal height conversion has not been established.

## How to interpret the evidence

| Observation | Selection test | Remaining uncertainty |
| --- | --- | --- |
| Possible guardrail | The [margin method](MARGINS.md) checks for a narrow repeated concentration of raised returns outside the paint search origin. Estimate height with at least four local ground returns and two raised returns within 24 cm laterally and 1.75 m along the trace. Require at least 35 cm separation. | The measured height is the mean elevation of the raised concentration above local ground. Airborne LiDAR cannot reliably resolve individual thin cables, post positions or the rail profile. |
| Possible retaining wall | Average class 2 heights in 15 cm transverse bins over ±1 m along the road. Refer heights to the actual pavement edge, including grade, banking and crown. Fit a line over six bins with at least five occupied. Require a slope between 1.05 and 4.8 vertical metres per horizontal metre, RMS residual below 13 cm, a low toe outside the edge within 3.5 m and observed rise of at least 1.05 m. | Sparse or occluded scans can miss a crest. A fitted line does not identify masonry or a construction date. Near-vertical walls with no sampled upper surface may be absent. |
| Possible graded bank | Keep shallower regular cuts as observations. Exclude from the automatic wall preview if the median slope is below 1.8, slope interquartile range exceeds 0.48 or median profile RMS exceeds 8.5 cm. | A smooth grass bank, reinforced face and retaining wall can have similar profiles. Review transitions at the ends. |

At a wall, extrapolate the fitted face inward to the nearby low ground to estimate its toe. Follow observed heights up to 3.5 m outward and stop at two successive absent bins or deviations above 27 cm beyond the initial rise. The highest supported elevation estimates the local height. `batter` is horizontal setback per metre of rise, away from the road. A value of 0.4 means a 2.5 m rise in a horizontal metre.

Trace each side independently. Distances follow the forward stripe even for reverse export. Split a trace across gaps over 2.6 m or lateral jumps over 20 cm plus 23% of station separation. Require four supported stations spanning at least four metres. Short gaps between vertices remain linear interpolations. `stations_m` and `heights_m` preserve the supported sample locations and estimated local heights. Medians over nearby samples reduce isolated scatter in structure paths and heights. No road vertices, width flags or original survey returns change.

`width_m` here is plan length along the line. `depth_m` is a procedural thickness. `height_m` is the median of the height estimates. `heading_deg` follows the first segment clockwise from projected north. Confidence is an uncalibrated ranking based on coverage and either run length or face steepness and fit. `preview` is false if less than 60% of the rows are supported, if minimum clearance from the fitted pavement is below 25 cm, for self-intersections and for the wall conflicts above. Inspect `conflicts`, `unsupported_rows`, `max_spacing_m` and `flagged_width_rows` before accepting a line. Interpolated clearance at survey stations is an early check. Final geometry needs a separate clearance check between stations.

## Hakone pilot observations

| Survey class | Runs | Eligible for preview | Approximate eligible plan length |
| --- | ---: | ---: | ---: |
| Raised line on the right | 20 | 16 | 215.3 m |
| Steep or graded face on the left | 17 | 4 | 215.0 m |

Four raised runs are too close to the estimated pavement. Thirteen face candidates are possible graded banks, one also too close. The eligible rails include 49 intervening rows without local support. The longest spacing between supported rail vertices is 2.51 m. The four eligible walls have six intervening rows without support. Their measured cross-sections are substantially steeper than many adjoining cuts.

| Forward station range, m | Median estimated rise, m | Estimated batter |
| --- | ---: | ---: |
| 0.00–29.26 | 1.90 | 0.420 |
| 100.85–199.04 | 4.52 | 0.408 |
| 480.77–537.25 | 3.41 | 0.412 |
| 603.42–637.43 | 2.54 | 0.391 |

In the [uphill Hakone footage](https://www.youtube.com/watch?v=0tRaf0sMR3g&t=980s), pale posts with darker parallel cables and [sloping patterned faces](https://www.youtube.com/watch?v=0tRaf0sMR3g&t=998s) are useful visual references. They help choose provisional styles. No frame is registered precisely enough here to infer an endpoint or dimensions. The adjoining Ashinoko Skyline has its own barriers and walls. The detector applies no route-specific construction style and ingests no footage.

Run `uv run --frozen pytest -q tests/test_roadside.py tests/test_margins.py` for mirrored synthetic terrain, signed crossfall, interruption and clearance cases, holdout isolation and correction replay.
