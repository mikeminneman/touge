# Hakone stage preview

[Ride the 3D road](http://127.0.0.1:8711/stage.html) · [Compare the two drives](http://127.0.0.1:8711/stage.html?view=drives&shot=5) · [Match the game camera](http://127.0.0.1:8711/stage.html?view=match&shot=5)

A local WebGL 2 review runs in a browser without starting ACR. Serve the existing dashboard with `uv run --frozen python scripts/serve.py`. The 3D export uses a previously prepared private stage. Saved screenshots are optional.

## How to use it

* **3D preview** starts on the straight looking at the double summit. Drag to look, scroll to change field of view, double-click to restore the road camera. Step 1 m with the arrow keys or 10 m with Shift. Ride advances at a nominal 14 m/s and stops at the end. Full road includes the approach and runoff. The coloured bar covers only the timed right verge. Hatching denotes weaker evidence.
* **Game + 3D** puts a real Drive 04 capture beside a camera on the measured road midpoint. Click a thumbnail for the estimated station. The HUD estimates distance along the course. It cannot give precise position, heading, suspension travel or lens settings. The last three frames have a frozen clock, so the viewer suppresses automatic placement. Explore the [runoff](http://127.0.0.1:8711/stage.html?m=607&grade=violet) separately.
* **Compare drives** matches the 18 new frames against 16 prior captures by distance, up to a 20 m separation. Use the Drive 03 selector to choose by landmarks or to compare the runoff. Both pictures remain unmodified. Actual times differ considerably between runs.
* **Copy preview link** records camera, station, colour controls, layer choices and trial options in a local URL. It sends no data to a service. A link reopens against the local export currently on disk. Preserve the matching export for comparisons across builds.

## Look development

| View | Light | Colour | Violet tint | Haze |
| --- | ---: | ---: | ---: | ---: |
| [Source](http://127.0.0.1:8711/stage.html?m=153) | 100% | 100% | 0% | 100% |
| [Muted](http://127.0.0.1:8711/stage.html?grade=cool&m=153) | 82% | 55% | 0% | 125% |
| [Slate](http://127.0.0.1:8711/stage.html?grade=slate&m=153) | 88% | 15% | 0% | 110% |
| [Violet](http://127.0.0.1:8711/stage.html?grade=violet&m=153) | 88% | 15% | 48% | 110% |

The driver preferred approximately 10–20% colour. Slate and Violet use the midpoint of that range. The tint is a separate artistic control over the blue-red cast in the distance. The right comparison is between those two presets under identical lighting. The controls describe shader weights in display RGB, not physical radiance, an engine colour profile or a colour measurement from a video. The sky and nearby survey ground stay unchanged. Haze lifts distant shadows. A mask protects the darkest colour samples. The preset values remain experiments.

[Try narrower white markers and an amber centre stripe](http://127.0.0.1:8711/stage.html?grade=violet&trial=1&m=153). Markers keep their original axes. The trial shows 36% of the provisional box width. Only centre paint is recoloured. The exporter distinguishes stripe groups on this pilot by horizontal distance from the sampled midpoint. All centre vertices fall within 1.12 m, and edge paint begins beyond 2.34 m. An ambiguous band or any mixed triangle suppresses the trial. Verify the classification before using it on another road.

## What the preview represents

The exporter reads the surveyed asphalt and paint triangles, measured terrain, true-colour satellite texture decoded from the generated DDS, lake, walls, posts and cables. Coordinates are local metres east, north and up. Eleven meshes use 32 bytes per vertex for position, normal and UV followed by 32-bit triangle indices. The browser samples the producer's UVs with no vertical flip. The 4,302 midpoint samples include the approach and runoff. The terrain joins the original survey rim. ACR's private builder performs additional overlap adjustments.

Road and grass finishes, direct light, contact shading and the 235 tree stand-ins are approximations. The viewer excludes proprietary models, engine shadows, post-processing, atmospheric simulation, culling, car physics, hood and HUD. It cannot certify gameplay, cables supporting a car or a lake sightline. Test material changes in ACR under the same weather and camera before accepting a new look.

## Repeat the review

Save the [baseline files](DRIVE_REVIEW.md#preserve-a-baseline) before replacing a build. Under the same private directory create `paths.json` with `prepared` set to the stage directory containing stage.json and `report` set to the matching package report. Use absolute paths. The export checks the stage identity, survey, placement counts, scenery digest, terrain boundary, physical mesh and texture registration. No game process is needed.

```powershell
$review = ".work/reviews/drive04"
$refs = Get-Content "$review/paths.json" -Raw | ConvertFrom-Json
uv run --frozen python integrations/stage_preview.py "$review/paths.json"
uv run --frozen python integrations/rail_ground.py $refs.prepared "$review/mesh.npz" --output "$review/rail-ground.json"
uv run --frozen python scripts/drive_review.py "$review/selection.json" $review $refs.prepared --archive-only
```

The last command is optional and requires the private screenshot selection. The archive preserves the primary Drive 03 log. The pilot comparison reads `generated/drive04/review.json` and `generated/drive-review.json`. Change these references when moving to another pair. Keep generated files, media, stage inputs and reports private.

Contains modified Copernicus Sentinel data 2023. See the [source register](../DATA_SOURCES.md) for survey, lake, vegetation, relief and footage credits.
