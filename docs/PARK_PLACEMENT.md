# Service park at Nagao

Keep the builder’s first feasible Monte Carlo placement for the southbound Skylines stage. It puts the park behind the driver at the timed start. The [route settings](../routes/skyline.toml) extend the surveyed ground around its footprint by 50 m. The builder levels this area for gameplay, blending back to the hillside over 40 m. The real Nagao entrance has no measured rally service park.

## Placement comparison

Both poses use the same 66° stage rotation. Radius and bearing locate the service target relative to gate zero in the builder’s horizontal frame. The clock starts about 250 m farther along the road.

| Check | Selected placement | Alternative, survey estimate |
| --- | ---: | ---: |
| Target radius, bearing, park yaw | 110 m, 195°, 195° | 165 m, 165°, 60° |
| Closest pavement to pad | 50.7 m | 57.4 m |
| Timed start to pad | 235 m | 66 m |
| Smallest angle to a pad corner from the forward heading at the timed start | 149° | 38° |
| Maximum cut / fill | 52.7 / 66.1 m | 42.8 / 47.8 m |

The alternative reduces earthworks but brings a steep artificial slope beside the launch. The selected pad still requires substantial fill. The heading comparison describes sight lines in plan only. Check the service camera, approach and first turns in offline Free Practice.

## What the first stationary check changed

The car and camera loaded above ground in Free Practice, with a bare graded hill visible behind the service area. A sweep of 112,896 discrete Monte Carlo poses against the prepared Build 9 ground left three that fit the entire 40 m blend and cleared the road, gates and physics boundary. They all had the original bearing and yaw. At radii of 110, 115 and 120 m, the worst fill was 66.10, 66.46 and 66.60 m respectively. The selected blend stayed outside a forward 90° cone at 61 samples in the first 300 m. On the current terrain the alternative above covers only 23.8% of the pad, and its blend enters that cone at every sample.

The builder does not expose an independent service camera heading. An alternative host park needs its own measured footprint. Do not treat the Monte Carlo sweep as a comparison of other templates. New trees in the disturbed area would need ground validation after the park is leveled.

## Recheck coverage and clipping

The narrow terrain covered only 15.91% of the predicted pad. The expanded terrain covers 100% to report precision **before packaging**. With a 400 m physics margin the builder cropped 2,199 ground triangles. The farthest vertex extended 133.34 m past the boundary.

Use `-WorldMarginM 600` for both placement and packaging in the [stage wrapper](../scripts/build-stage.ps1). This left about 66.66 m spare on that side. The collision writer retained all 4,746,359 triangles, with zero cropped.

Follow the [private build checks](PREVIEW.md) with matching job, spec and report paths.

```powershell
$ir = Join-Path $job 'ir/TougeSkylinePilot'
$fit = Join-Path $job 'fit.json'
$spec = Join-Path $job 'spec/tougeskylinepilot.json'
$report = Join-Path $private 'acr/additive/stage-tougeskylinepilot.report.json'
uv run --frozen python -m touge.park_fit $ir $fit $report
uv run --frozen python -m touge.preview $ir $spec --report $report
```

Require a supported target, full pad coverage and matching source and baked triangle counts. Check the package log for zero cropped triangles. Recalculate after changes to terrain, gate locations, template or rotation.

For the alternative, use the same local bounds and target from [park_fit.templates](../src/touge/park_fit.py), applying the second pose above. Sample FY2019 Virtual Shizuoka class 2 heights with [terrain.interpolate](../src/touge/terrain.py). Use the upper median on a 10 m grid starting at the local minimum corner, then subtract 3 cm. Estimate cut and fill on a 2 m grid through the 40 m smoothstep transition. This method reproduced the selected cut and fill within 0.1 m. Rounded bounds, interpolation and grid spacing limit precision. Only the selected placement has package measurements.
