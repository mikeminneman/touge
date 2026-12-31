# Foliage pressure in the Skyline preview

This is an offline comparison of input geometry along the route. It uses approved placement lists, recorded mesh bounds and LODs, original cards and compressed colour atlases. It reads no live game data and makes no package. Frame time, actual GPU overdraw, material response, shadows, visibility through terrain and pop-in still require separate measurement in the preview tool.

## What to compare

Use the same camera, field of view and lighting for both sides. Wait until the visible tiles are resident. Keep the contact locations fixed during the comparison. The addresses below use guide metres. The CSV also includes the corresponding timed distance.

| Guide m | Preview check at 81° horizontal | Main contributors |
|---:|---|---|
| 440.5 | Strongest total projected card area in v3 and v4. The right half of v4 contributes 9.10 of 15.23 screen equivalents. | The inherited plants contribute 8.98. Both hedge models together add 4.14. Changing distant grass has little leverage here. |
| 5,120.5 | Largest projected triangle count. The v4 estimate splits into 244,837 on the left and 185,773 on the right. | Middle-distance planting alone contributes 184,033. Compare retaining the close silhouettes while limiting additional low cover at distance. |
| 10,550.5 | Highest v4 thresholded area, 6.23 screen equivalents. | Hedge cards contribute 2.60. Carpet and skirt together contribute 2.14. Check bank visibility and road-edge shape before removing either layer. |
| 12,310.5 | Largest v3 increase over v2, 54,470 triangles. | Check the added hillside and fill layers independently of the inherited vegetation. |

### Matched driver samples

All totals include the same 26,632 inherited plants. The two gantry instances in the 26,634 original placement count are excluded. The v3 camera set includes 688,310 additional plants. The v4 preview has 991,772 additional plants, for a total of 1,018,404.

| Selection | 81° p95 projected triangles | Peak triangles | p95 card area, screens | p95 after mask, screens |
|---|---:|---:|---:|---:|
| Inherited only | 66,576 | 228,474 | 1.53 | 0.47 |
| v2 | 264,138 | 350,919 | 6.99 | 2.94 |
| v2 plus both additional hills | 268,960 | 351,336 | 6.99 | 2.94 |
| v3 excluding undergrowth fill | 281,303 | 365,834 | 7.20 | 3.01 |
| v3 excluding lip fill | 277,907 | 364,196 | 7.29 | 3.02 |
| v3 all | 290,283 | 378,694 | 7.49 | 3.09 |
| v4 all | 336,492 | 430,610 | 9.92 | 4.67 |
| v4 carpet 40–65 m | 324,334 | 418,606 | 9.82 | 4.61 |
| v4 carpet 25–45 m | 313,721 | 407,070 | 9.58 | 4.49 |
| v4 without carpet | 299,400 | 391,490 | 8.39 | 3.77 |

The first alternative to review is a 40–65 m carpet range against the complete 70–105 m preview. The number of in-frustum roots at p95 falls from 14,520 to 13,320. Projected card area changes by only about 1%. A camera with heavy alpha overlap calls for inspecting the closest overlapping cards. A shorter far cutoff mainly saves instance work. Keep the full input available to check for a visible moving edge. The 25–45 m and omitted variants are diagnostics.

| Horizontal FOV | v2 p95 triangles | v3 p95 triangles | v4 p95 triangles | v4 p95 card area |
|---:|---:|---:|---:|---:|
| 55° | 295,471 | 321,240 | 379,803 | 13.91 |
| 81° | 264,138 | 290,283 | 336,492 | 9.92 |
| 90° | 260,392 | 286,198 | 328,853 | 8.88 |

A narrower field can raise detail because the same model subtends more of the screen. At 55° the v4 peak moves to guide 965.5 m with 469,043 projected triangles.

## How the estimate works

The reference line is the pinned 1 m survey-axis table. It carries local east, north and absolute survey elevation, guide and timed distance. The 2,802 camera samples are spaced at 5 m, including approach and run-out. Each camera uses a 1.33 m eye height, the next 5 m of measured grade, a downward bias of 0.044 in the local upright direction and 16:9 aspect. A root's transformed model centre determines its screen half. A bend can put a plant on the opposite half from its geographic roadside.

1. Convert Stage IR east, absolute up and south to local east, north and up. Preserve the original quaternion and nonuniform scales. Measure the union of the original mat LOD bounds in metres. For the earlier cohorts use the archived model readback.
2. Check the scaled bounding sphere against the eye frustum and authored end distance. Count the fade interval separately and assume full draw cost until its end. Original ground cover uses the recorded 100–150 m convention. There is no extra cutoff for inherited trees. Stock and authored plants are included in the triangle count.
3. Approximate relative diameter as `radius × max_scale × aspect / (tan(horizontal_FOV / 2) × distance)`. Select the first matching detail threshold. Mat thresholds 0.105 and 0.043 are assumptions taken from the earlier authored cards. The current WebGL viewer can use different levels, proxy trees and shader choices. These totals are comparable projections of source detail, independent of the actual WebGL draw counters.
4. For authored cards only, sum projected triangle area from both possible viewing sides. Evaluate the area-normal Jacobian from the local view vector and the model's inverse transform, including the absolute scale determinant. Use a 24 × 24 grid on each of three two-sided cube faces. Project at the model centre and approximate edge clipping using its sphere. This approximation is weakest within two radii, reported separately in `close_roots`.
5. For the mask estimate, sample 256 equal-area subtriangle centroids per UV triangle from the original level-zero DDS opacity map. Count alpha 26/255 and above. The resulting area is the sum of projected card coverage, so it can exceed one full screen. It ignores depth rejection, alpha-to-coverage, runtime texture filtering and shader animation. Stock leaves have no original alpha input here. They contribute only a separate coarse box proxy, never an invented opacity fraction.
6. A signed HISM receipt gives the membership of the v2 and v3 additions. Their recorded cluster totals are static offline measurements. In the per-side CSV a component can touch both halves. Summing these counts gives component-side touches, not unique draw calls. New mat groups use estimated template/square bins and 8,192-root splits. No engine cluster counts are asserted for the preview-only variant.

| Measured additions | Components | Leaves | Total nodes | Component payload bytes |
|---|---:|---:|---:|---:|
| v2 | 1,130 | 9,656 | 10,694 | 60,112,914 |
| v3 | 1,474 | 12,442 | 13,773 | 94,817,386 |

## Replay and files

Use the existing local checkout and signed review data. Commands below write only to new cost folders. Replace each label on subsequent runs. Both the authored mat files and the read-only v2/v3 reports are inputs. The scripts reject unexpected pins and mismatched common layers.

```powershell
$uv = '.work/tools/uv.exe'
$ticket = '.work/skyline/growth/v4/ticket.json'
$pin = '46e1fa549a96c4412da52f19b65bb3291c9611dc3f861490eed5796560c48dcc'
& $uv run --frozen --offline --no-sync python -B -m integrations.foliage_cost route-cost
& $uv run --frozen --offline --no-sync python -B -m integrations.foliage_cost mat-cost --ticket $ticket --pin $pin
& $uv run --frozen --offline --no-sync python -B -m pytest -q tests/test_foliage_cost.py
```

The local output root is `.work/skyline/foliage-native/cost/`. Each run has `summary.json`, `views.csv` and `views.npz`. The CSV contains one row per group, camera, FOV and screen half. The numeric array is indexed by station, FOV, side, layer and metric, in the orders declared by the summary. The summary includes the p50, p95, maximum and its location for each metric. Avoid comparing independently located maxima as if they occurred in the same view.

The saved comparison folders are `sensitivity` for the v2/v3 subsets, `v4` for full mats and `v4-cull` for shorter carpet ranges. The latter reuses the earlier signed projections of unaffected layers. It adds alternative columns with the same poses, so select a named group before summing. The saved source can be replayed with the following command. For a fresh preview use the matching locally verified summary and array digests.

```powershell
$source = '.work/skyline/foliage-native/cost/v4'
$summary = '271ba0a75183fb79491fcf22368355456bebad584480da13f8135f82c41a688e'
$arrays = 'bb2a81e387c0d4505e1bffc25a805841ffef23030a5318a6f91bec7b17c47a5d'
& $uv run --frozen --offline --no-sync python -B -m integrations.foliage_cost_options $source $summary $arrays $ticket mat-cull-review
```

## Viewer performance checks

At the stress points, measure frame and GPU intervals with equal resolution, antialiasing, lighting and resident tiles. Separate moving-camera, stopped-camera and split-drag trials. Capture frame tails as well as medians and confirm silhouettes against the unmodified view.

- Cache frustum slopes per camera and conservative root radii on tile load. Reject entire off-screen tiles only when their bounds enclose all foliage.
- Check the squared end distance before computing a radius or screen size. Preserve the separate sun-frustum logic, since an off-camera object may cast a visible shadow.
- For split dragging at a fixed camera, reuse selection and per-layer instance buffers while source version, lighting and detail settings stay fixed.
- Test a shorter shadow distance for the lowest mats independently of their visible range. A shadow update should never hide the original before/after control.

These are experiments for the viewer. No quality preset is switched automatically.
