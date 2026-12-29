# Keeping retaining wall panels together

At a bend, two adjacent blocks can touch at the top and leave daylight between their lower corners. A cap that follows every high sample can also look like a staircase from the driver's seat. This pass uses the existing measured bases and supported heights to fit a continuous crest on eligible walls. The exact masonry pattern is an interpretation.

## Reproduce the comparison

1. Package and archive an unplanted reference with slim markers, compact terrain, reviewed aprons and gutters. Keep its report, survey and local history entry. See [the Skyline recipe](STAGE_RECIPE.md) for the complete dependencies.
2. Repeat its options with `-CopingControl` pointing at the reference's private `paths.json`. Use a fresh archive number. The reference must resolve to exactly one local preview.
3. Inspect the per-wall outcomes in `validation.roadside.coping.walls`. Recheck marker clearance with `scripts/check_delineators.py` and compare both manifests with `scripts/compare_stages.py`. A new paint reference and planting plan must come from the new geometry.

## What stays fixed

The stage, survey, original strips and collision must agree with the dry control before fitting. The final grass triangles exclude the paved branches and drains. Their hashes, exact masks, marker plan and setback search are checked again after regeneration. This prevents a successful wall check against a buried or superseded ground surface.

Only accepted, unedited steep-ground profiles qualify. The solver limits the fitted crest to the supported height envelope, keeps the front lip, partitions the wall into the existing number of panels and checks overlap along the full joint. Its clearance tests cover the pavement, ground, posts and nearby structures. A failed fit retains the complete original run. A registration error stops the build.

## Results and remaining checks

On two early controls, the independent check of 187 internal joins on the 15 accepted runs found a minimum overlap of 10.009 mm along the local tangent and 9.003 mm on a secant. Sixteen joins needed end adjustments. These are modelling tolerances. The survey cannot resolve individual concrete joints at this precision.

In the B20 to B22 package comparison the block and cap meshes changed. Display triangle count, texture contents, planted positions, wheel surface and package size stayed fixed. All 502 markers cleared the roadside strips, with a minimum separation of 36.69 mm. The marker test excludes the native tree meshes.

| Outcome | Runs | Follow-up |
|---|---:|---|
| Continuous | 15 | Inspect both directions for dark seams or a repeating crest |
| Cap intersects ground | 1 | Keep the existing wall and review the visible opening near 4,056.8 m |
| Marker conflict | 1 | Keep the original run and setback |

The gate station, centreline chainage and distance from the timing line use different origins. Use the [local comparison viewer](http://127.0.0.1:8711/pass.html?project=skyline&vs=22&m=4057) for the listed survey station. A moving game check remains necessary.
