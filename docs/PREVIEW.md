# Hakone menu art and service park

The first driving test showed a Wales picture in the menu and a view from below the road in the service park. These use separate parts of the stage. A missing picture lets the host stage supply its own art. The original build explicitly disabled service park relocation, leaving the host park far from the Hakone ground. Replay cameras and the car intro are separate again.

## Location photograph

Drive 02 showed the native route overlay on top of the survey illustration, which already contained a highlighted bend. Hakone now supplies a [Kojiri Pass photograph](../DATA_SOURCES.md#downloadable-reference-photographs) without added cartography. The picture shows the pass junction. The game still generates its own route map. The new composition needs a menu check.

The optional `routes/ID.references.json` file selects a reviewed Wikimedia Commons JPEG by filename in `menu_photo`. The [importer](../src/touge/references.py) checks the original file hash. Stage preparation reads only the chosen file, encodes a landscape and portrait crop, and carries the author, source, license and change notice in both PNGs and the prepared stage. A changed hash halts the build. Review the original and its terms before refreshing the manifest. Preserve the attribution separately with any downstream work because texture encoding can discard metadata.

## Survey fallback for projects without a selected photograph

1. Run the normal [stage preparation](ACR.md) from an exported pilot. [prepare_stage.py](../integrations/prepare_stage.py) works in a new private directory. It passes the prepared Stage IR and the local `data/processed/hakone/cloud.npz` crop to [preview.prepare](../src/touge/preview.py).
2. The renderer converts the east/up/south road into the survey plane using the EPSG:6676 origin. It chooses a tight 70 m arc and draws shaded survey relief, two-metre ground contours, approximate pavement boundaries and an orange route symbol. The symbol follows the IR midpoint. It does not measure paint. The source is [Virtual Shizuoka FY2019 and the route guide](../DATA_SOURCES.md). Credits travel in PNG metadata and the stage source attribution.
3. The prepared IR receives `menu/art.png` (1920 × 1080, backdrop, banner and lobby crops) and `menu/tile.png` (812 × 1474, location card). Keep both in the ignored job directory. The [pinned spec generator][spec] discovers these files and records `Menu.ArtPng` and `Location.TilePng`. The generated route map and height profile have their own inputs. The builder still uses a host template internally.
4. [build-stage.ps1](../scripts/build-stage.ps1) checks both paths, image format, dimensions, credit and service park selection before packaging. A reference to the correct PNG in a spec cannot establish what a running menu displays.

## Service park placement

The wrapper selects `-ServicePark MonteCarloServicePark`. The [builder's placement search][park] tries targets around **the first gate**, which is uphill of the timing start. It tests successive radii in 5 m increments, then bearings and pad rotations in 15° increments. It accepts the first pose keeping the rectangular pad at least 50 m from all gate centres and edges. That includes a 40 m blend. It samples ground every 10 m, levels the pad, hides the host park and moves its target points. The global `GroundOffset` also moves the road. There is no independent service camera height switch here.

The search does not require the whole pad to lie on surveyed terrain. The new check rejects a fallback to gate height, missing relocated or streamed actors, an unmodified collision pad, missing visual pad information, or a service target outside the ground triangles. Partial footprint coverage is reported separately. The target can stand on solid ground while a distant part of the park hangs beyond the terrain.

## Repeat the checks without launching the game

Use matching outputs from one build. In PowerShell, set `$job` to the job directory printed by the wrapper and `$private` to the private builder output directory for its packaging pass. Keep the private report local.

```powershell
$ir = Join-Path $job 'ir/TougeHakonePilot'
$spec = Join-Path $job 'spec/tougehakonepilot.json'
$fit = Join-Path $job 'fit.json'
uv run --frozen python -m touge.preview $ir $spec

# Only when a private package report already exists
$report = Join-Path $private 'acr/additive/stage-tougehakonepilot.report.json'
uv run --frozen python -m touge.preview $ir $spec --report $report
uv run --frozen python -m touge.park_fit $ir $fit $report
```

[park_fit.py](../src/touge/park_fit.py) also accepts an existing UTF-8 `service-park-survey` text file as its last argument. It compares available templates by target support and covered area. It only reads the summaries, prepared geometry and [stage-fit][fit] rotation. No template dimensions are bundled. The forecast uses rounded inputs. Small changes near the 50 m limit can change which pose the search chooses. Repeat it after changes to the direction, gates, terrain, template or pinned builder.

## Four-sheet pilot observation

With the enlarged physics region at 42°, the private build reported the following for the forward Monte Carlo park.

| Check | Result |
| --- | --- |
| Approximate footprint | 431 × 206 m |
| Target | 110 m from gate zero, 1.49 m above pad elevation |
| Ground | 232 sampled locations, 3,924 collision vertices moved |
| Estimated footprint on survey triangles | **24.33%** |
| Forecast compared to report | Same coverage, target within 0.004 m from rounded values |

The remaining unsupported area extends toward the distant refuel end. Target height describes a reference actor. It cannot establish the player camera height. The revised service view and menu still need inspection in a new offline session.

For this pose, the farthest corner plus blend and a 3 m allowance suggests a 545 m radius around the forward start. Check the footprint without downloading anything with `uv run --frozen python -m touge.terrain build/hakone/stage --start-radius 545`. The four-sheet configuration would also need sheets `08MF8006`, `08MF8007`, `08MF8016` and `08MF8017` for the projected park and blend. Review source availability before changing `terrain_tiles` and `terrain_start_radius_m` in the route config. Recheck actual clipped terrain against the next builder report. A radius by itself guarantees no coverage beyond the selected sheets.

For another route, verify the EPSG:6676 survey frame and crop coverage. PNG metadata comes from the prepared stage's `name` and `sources.attribution`. Forward and reverse drives share the same location title. Keep the image and level inputs private. Run `uv run --frozen pytest tests/test_preview.py -q` for synthetic rendering, placement, coverage and fallback checks.

[spec]: https://github.com/icq4ever/ACRMapGenerator/blob/a956e4851bda3d8bf821878a00b4a785a4122e81/builder/scripts/gen-ir-spec.ps1
[park]: https://github.com/icq4ever/ACRMapGenerator/blob/a956e4851bda3d8bf821878a00b4a785a4122e81/builder/tools/acr-ref/ServicePark.cs
[fit]: https://github.com/icq4ever/ACRMapGenerator/blob/a956e4851bda3d8bf821878a00b4a785a4122e81/builder/tools/acr-ref/StageFit.cs
