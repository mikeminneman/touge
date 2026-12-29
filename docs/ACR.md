# Assetto Corsa Rally integration

**Status on 2026-12-28** · Four private drives reached the finish. Pilot 04 passed forward packaging and both placement checks. [Review it in the browser](STAGE_PREVIEW.md) without launching ACR. The default build command stops after placement.

| Pilot check | Southbound | Reverse |
| --- | ---: | ---: |
| Stage road midpoint path | 861.14 m | 861.14 m |
| Approach / timed / runoff | 178.96 / 561.67 / 120.50 m | 211.05 / 529.56 / 120.53 m |
| Gates including two intermediate splits | 89 | 88 |
| Start grade magnitude | 7.82% | 9.16% |
| Departure from a straight chord around start | 0.723 m | 0.736 m |
| Maximum gate centre mismatch in exported GLB | 0.0291 mm | 0.0296 mm |
| Draft pace note tokens | 7 | 6 |
| Offline placement | Passed | Passed |
| Private package | Passed twice | Pending |

**Start risk.** We search the first 250 m for a launch with enough room for 500 m of timing. The [upstream guidance][exporter] prefers less than 5% grade and no more than 0.75 m deviation across the 60 m launch window. Both starts still exceed the grade preference. The forward spec uses Japan, tarmac, 0.562 km and the host-region fit reports 132° rotation with a 283 × 508 m route footprint.

## Where the calls came from

![Draft pace notes on the timed section](../site/reports/pace.png)

[Preparation](../integrations/prepare_stage.py) passes the road midpoint in east and north metres, its cumulative distances, survey heights and both timing limits to [the pinned pace note generator](https://github.com/icq4ever/ACRMapGenerator/blob/a956e4851bda3d8bf821878a00b4a785a4122e81/src/acr_map_generator/export/pacenotes.py). We enable gentle bends. For this analysis alone it samples every 2 m and applies an 8 m Gaussian filter to reduce false corners from small lateral deviations. The collision mesh stays unchanged. Signed heading changes identify direction. Severity is graded from the square root of total turn in degrees divided by minimum radius in metres. Elevation helps detect crests. ACR Map Generator also adds straight distances and a finish call.

The forward draft calls right 3, left 2, 170, right 5, 90, right 3 and finish. The left turns 140° with a 24.4 m minimum radius on the smoothed path. The planned 90 m lead is clipped at the start for both opening calls. The first bend starts at 5 m, the second at 73 m. The builder mapped all four turns to the rebuilt road and read back eight ordered rows. The game controls actual delivery. Check the opening pair for crowding, the corner grades for speed and the finish for timing. The map shows the geometric draft, without recorded speech.

## What we reused

| Source inspected | Decision and checks |
| --- | --- |
| [ACRMapGenerator 0.13.0][generator] · a956e48 · MIT or Apache-2.0 | Use its Stage IR interface, pace note generator and bundled builder. The stage IR, provider registry and surface test modules passed 17 tests. Its C# acr-ref and acr-additive projects compiled with .NET SDK 10.0.405, with warnings. |
| [ACR Extra Stages][extra] · 387a4db · MIT or Apache-2.0 | Built its standalone acr-ref and ran stage-fit against the pilot as a second compatibility check. Use the ACRMapGenerator fork for non-DR2 builds. It provides a spec generator and additional menu and road support. |
| [Contour Track Painter][contour] · 048bed4 · MIT | Ran its six LiDAR import tests. The [raster importer][import] uses a north-up single-band projected GeoTIFF. Its [camber editor][camber] applies user-defined bank and width changes. Useful for comparison, particularly as an editor. Its input model omits the individual laser returns needed for Touge's holdout tests. |

No stage definitions, release builds, game packages or sample routes from these projects are bundled. Review [upstream licensing][licence] and [official build terms][terms] before publishing. Keep data credit in previews and preserve the tool credit and link when illustrating output made with ACR Map Generator. The stage uses original survey inputs described in [DATA_SOURCES.md](../DATA_SOURCES.md).

### Where the provider fits

The [architecture][architecture] separates Python geography from game-specific cooking. The [data source list][sources] mentions Shizuoka as a candidate. The inspected revision implements [Japanese GSI imagery][aerial], with no equivalent Shizuoka point provider.

[CachedShizuoka](../integrations/shizuoka.py) implements the [point provider protocol][registry] against Touge's cached FY2019 LP Ground ZIPs. It restricts lookups to EPSG:6676 and streams 250,000 LAS points per chunk, retaining classification, return metadata and intensity close to the supplied line. Its coverage check means a cached sheet intersects the query. The probe explicitly lists missing corridor sheets.

For the 3,910–4,770 m reach the unmodified [upstream processor][cloud] consumed sheets 08MF8027, 08MF8037 and 08MF8038. It selected **866,183 ground last returns** within a 20 m band of the guide samples and wrote five 0.5 m intensity GeoTIFFs using zero network requests. These counts cover the corridor, including the roadside. No canopy layer was supplied, so the upstream open-road statistic has no evidentiary value here.

The provider supplies intensity. A separate terrain provider is needed to give the stock fitter a local elevation raster. The [upstream route graph][graph] follows linked ways, favoring matching road references. Its [centreline step][centre] retains the guide and offers a LiDAR suggestion separately. It measures crossfall against a terrain raster with a planar cross-section. [Upstream terrain meshing][terrain] triangulates the road, banks and adaptive background grid together, then partitions whole triangles into tiles. Touge retains its fitted crown, dense sampled pavement and held-out residuals by exporting the road mesh directly at the Stage IR boundary.

## Reproduce the checks

Start in the repository root with PowerShell 7, Git, uv and a .NET 10 SDK on PATH or in `.work/acr/dotnet`. Run the [main pipeline](../README.md) first. Fetch the exact upstream commit once on a new checkout.

```powershell
git init .work/acr/ACRMapGenerator
git -C .work/acr/ACRMapGenerator fetch --depth 1 https://github.com/icq4ever/ACRMapGenerator.git a956e4851bda3d8bf821878a00b4a785a4122e81
git -C .work/acr/ACRMapGenerator checkout --detach FETCH_HEAD
uv sync --frozen
uv run --frozen pytest -q tests/test_acr.py
pwsh -NoProfile -File scripts/build-stage.ps1 -Ir build/hakone/stage
```

The [wrapper](../scripts/build-stage.ps1) reads `stage.json` and `collision.glb`, then puts a fresh copy with draft pace notes, terrain, paint, tree references and survey artwork, the spec, and `fit.json` in the printed `.work/acr/checks/<run>` folder. Upstream `uv-fit` reads the GLB. Its messages about missing texture coordinates are expected for collision geometry. The builder computes road UVs from `road_line`. Upstream [stage-fit][fit] can return exit code zero for failed placements, so the wrapper checks the report itself. Its default 9 km threshold flags the planned full route for separate testing.

To redraw the call sheet, set `$job` to the printed check folder and run `uv run --frozen python scripts/pace_review.py "$job/ir/TougeHakonePilot/stage.json"`. This short-stage report uses the prepared JSON and requires no game assets.

To repeat the optional provider experiment, use the pinned generator's own environment. This leaves Touge's Python dependencies unchanged.

```powershell
$env:PYTHONPATH = (Resolve-Path src).Path
$env:ACRMG_HOME = Join-Path $PWD ".work/acr/settings"
uv run --project .work/acr/ACRMapGenerator --frozen --with laspy==2.7.0 --with shapely==2.2.0 python integrations/shizuoka.py
```

Read `.work/acr/sample/pointcloud/index.json` and `.work/acr/sample/manifest.json`. The probe registers the provider for that process only. It does not modify the upstream checkout.

### Contract checked against code

[Stage IR v2][contract] uses metres and a right-handed frame. [Touge's exporter](../src/touge/acr.py) maps local east, north, up to east, absolute survey elevation, south. It bakes coordinates into vertices since [Glb.cs][glb] ignores node transforms. The projected origin and WGS84 start locate the road. The surface code `TSD+` resolves to `PM_SurfaceTarmacSmooth` in the [upstream material table][materials].

The [C# reader][reader] needs one crossing per gate and reads the collision bounds, triangle count and material paths. It uses the position of an end-sequence vehicle trigger when supplied, even though the spec lists triggers among ignored fields. Touge places that stop in the runoff. The road grid provides true left and right edge heights at each selected row. Timing, gates and gate-based respawn share the same distance scale. The exporter reopens the GLB to check faces, material, bounds, edge positions, handedness and centre heights. The adapter adds measured terrain near the road. The private adapter adds distant terrain. Object collision and driver review remain open.

### How the collision seam check works

`validate` reopens the serialized `collision.glb` with vertex merging disabled. For the pilot, 4,302 cross-sections of 53 vertices form a 4,301 × 52 grid of cells. Every triangle edge must lie within one cell. The check pairs the edges in both travel directions, including each diagonal, and confirms both sides reference the same two vertex indices. Only the four outer sides of the strip can have exposed edges. Duplicate vertices, repeated faces, missing faces and unmatched edges fail validation.

`max_shared_gap_m` measures the distance between corresponding endpoints on the two triangles that meet along each edge. A continuous slope can change height by several centimetres from one station to the next while the shared edge still fits exactly. The separate gate test compares every crossing and both edges to the selected mesh row within 1 mm. New exports also save a digest of all float32 positions in `stage.json`, so a changed height between gates fails even if the edited mesh still shares indices.

The [corruption tests](../tests/test_acr.py) rewrite real GLB buffers in temporary folders. They include a 30 mm split on one triangle, an unwelded seam with coincident positions and a 30 mm change to a shared vertex. A valid surface with mixed diagonals and shuffled triangles passes. These checks cover the exported pavement. Survey accuracy, game cooking and wheel contact require separate validation.

## First driving build · 12 m verges

The original road-only package attempt failed the builder's empty-section check. [Terrain sampling](../src/touge/terrain.py) originally added strips out to 12 m on each side in the private adapter. The heights use eight nearby class 2 points with distance weighting and a penalty for large deviations. Of 86,040 new samples, 38 have no ground return within a metre horizontally. The median nearest distance is 9.6 cm and the maximum is 1.43 m. The generic grass material `GRS+` is provisional throughout the strips. A drop at a curb or a bank needs a different review from a crack.

The [attachment check](../src/touge/terrain_ir.py) reuses the original pavement vertices across all 8,602 boundary edges. The prepared collision has 447,304 pavement and 172,040 ground triangles. All 924,643 shared edges meet with zero gap. These checks apply to the serialized input to the game builder. Wheel contact and render geometry need separate tests.

## Revised pilot · offline evidence

Run `uv run --frozen touge generate --project hakone --site` before the placement check. The adapter consumes that project’s resolved scenery, survey and mesh. It checks stale inputs. The same preparation runs on new projects through `touge build --project ID`, with unique location and stage IDs. Use `-Id` and `-LocationRow` explicitly when calling the private PowerShell wrapper directly for another road.

| Component | Result | Remaining field check |
| --- | --- | --- |
| [Terrain](TERRAIN.md) | 347,471 m² from four sheets, 8,706 exact boundary joins and ground at least 104 m beyond the road | Horizon and banks |
| [Asphalt](ASPHALT.md) | Darker material and matching edge, with 11,148 triangles using planar UVs | Wear, stretching and 88 m without a decorative edge strip |
| [Lines and posts](PAINT.md) | 75,914 forward paint triangles and 30 visual posts | Paint widths, colour, gaps, post locations and visibility |
| [Trees](TREES.md) | 235 visual references, 26 clearance exclusions, no trunk collision | Species, roots, canopy density and road clearance |
| [Menu and park](PREVIEW.md) | Kojiri Pass photograph and a relocated park with ground under its main target | The target says little about camera framing. Only 24.33% of the park footprint has survey coverage. |
| [Retaining walls and rails](ROADSIDE_IR.md) | 47 visual runs and 241 posts | 23 inferred lines, 15 visual offsets, clipping and 13 deferred traces |
| [Regional scenery](HORIZON.md) | 24.576 km square, [Sentinel-2 colour](SATELLITE.md), Lake Ashi at 723 m | Right verge, LOD, sightlines and the transition to lower-resolution elevations |

The 42° placement applies to both directions. Drive 02 completed in 48.054 s with the survey menu artwork and tree pass. Its right horizon was empty. [Drive 03](DRIVE_REVIEW.md) added walls, cable rails, a pass photograph and a regional backdrop. The ground beyond the survey used a projected host material. Pilot 04 passes its own UV coordinates and satellite texture through a [private, version-checked builder copy](HORIZON.md). Keep the last driven installation separate from these outputs.

## Private packaging

The Steam installation was build 26756580. The [mapping metadata][mapping] referred to an earlier verified build. With user approval, the upstream [local mapping utility](https://github.com/icq4ever/ACRMapGenerator/releases/tag/v0.9.2) briefly launched ACR to create matching local metadata. We used the v0.13.0 release tools, including retoc. The builder checked the local mapping against the installation before extraction. Keep the mapping specific to that game build. Consult the [builder setup][setup] after updates. The wrapper itself never creates a mapping, starts the game or installs a stage.

With those inputs available, the optional command below checks the supplied mapping, stages local templates and requests the additive builder's offline verification. Set the variables to paths on the build PC. The command requires the game and LocalAppData to share a volume for hard links.

```powershell
pwsh -NoProfile -File scripts/build-stage.ps1 -Package -Game $env:ACR_GAME_DIR -Usmap $env:ACR_USMAP -Retoc $env:RETOC
```

The first two builds preserved eight registry tables. Both later tree builds passed verification and preserved all ten exported tables byte for byte on round trip. See the [repeatability checks](../VALIDATION.md#build-checks) for differences between the packed files.

The private package destination is `%LOCALAPPDATA%\Touge\builds\<run>\acr\additive\dist`. Keep its contents and mappings local. The [pilot file helper](../scripts/pilot_files.py) is separate from the build. A read-only preview with all six real packages reported no conflicts. The installer also passed mock-directory tests for interrupted operations and changes to installed files.

### Preview and remove a private pilot

Close ACR first. Use the verified output folder as `$dist` and an absolute game root. These previews do not change files. The second command is for a previously installed pilot.

```powershell
$mods = Join-Path $env:ACR_GAME_DIR "acr/Content/Paks/~mods"
uv run --frozen python scripts/pilot_files.py install --source $dist --mods $mods
uv run --frozen python scripts/pilot_files.py remove --mods $mods
```

For an authorized local test, add `--apply --expect <receipt_sha256>` to the chosen preview command using the printed digest. Keep the receipt. The tool copies six named files, creates a missing mod folder only on install and rejects other packages or registries. It never launches the game. Removal checks every hash before deleting the pilot's files. If a file changed, resolve the conflict manually. An incomplete rollback retains a `.touge-hakone.pending` folder. Avoid running another installer or the game during a change.

## First drive · Steam build 26756580

A Peugeot 306 II Maxi completed the [forward export](../VALIDATION.md#build-checks) in Free Practice. The HUD rounded the distance to 0.6 km. The clock started and showed both splits at 13.785 and 19.552 seconds. The finish time was 27.045 seconds, followed by a stop prompt. The HUD displayed the generated turn and distance cues. Spoken timing, the final stop result and recovery remain unverified.

The service park camera looked up from beneath the terrain. The driver reported a Wales preview. The bare 12 m strips left large gaps beyond their edges, asphalt appearance was wrong, and painted lines and roadside markers were absent. The basic driving check revealed these presentation issues.

After the game exited, receipt-based removal restored the original folder layout. The inventory of 185 base package files matched by name, length and last modification time.

[generator]: https://github.com/icq4ever/ACRMapGenerator/tree/a956e4851bda3d8bf821878a00b4a785a4122e81
[extra]: https://github.com/cherrymcgerry/acr-extrastages/tree/387a4dbdbeb5588991f0c0252c0c23c48770f752
[contour]: https://github.com/generaljudas/contour-track-painter/tree/048bed4445e3318e3c1bddcaba4febe29eaf28f0
[import]: https://github.com/generaljudas/contour-track-painter/blob/048bed4445e3318e3c1bddcaba4febe29eaf28f0/app/lidar_import.py
[camber]: https://github.com/generaljudas/contour-track-painter/blob/048bed4445e3318e3c1bddcaba4febe29eaf28f0/app/camber_geometry.py
[licence]: https://github.com/icq4ever/ACRMapGenerator/blob/a956e4851bda3d8bf821878a00b4a785a4122e81/docs/licensing.md
[terms]: https://github.com/icq4ever/ACRMapGenerator/blob/a956e4851bda3d8bf821878a00b4a785a4122e81/TERMS.md
[architecture]: https://github.com/icq4ever/ACRMapGenerator/blob/a956e4851bda3d8bf821878a00b4a785a4122e81/docs/architecture.md
[sources]: https://github.com/icq4ever/ACRMapGenerator/blob/a956e4851bda3d8bf821878a00b4a785a4122e81/docs/data-sources.md
[aerial]: https://github.com/icq4ever/ACRMapGenerator/blob/a956e4851bda3d8bf821878a00b4a785a4122e81/src/acr_map_generator/sources/imagery/aerials.py
[registry]: https://github.com/icq4ever/ACRMapGenerator/blob/a956e4851bda3d8bf821878a00b4a785a4122e81/src/acr_map_generator/core/registry.py
[cloud]: https://github.com/icq4ever/ACRMapGenerator/blob/a956e4851bda3d8bf821878a00b4a785a4122e81/src/acr_map_generator/process/pointcloud.py
[graph]: https://github.com/icq4ever/ACRMapGenerator/blob/a956e4851bda3d8bf821878a00b4a785a4122e81/src/acr_map_generator/process/route.py
[centre]: https://github.com/icq4ever/ACRMapGenerator/blob/a956e4851bda3d8bf821878a00b4a785a4122e81/src/acr_map_generator/process/centreline.py
[terrain]: https://github.com/icq4ever/ACRMapGenerator/blob/a956e4851bda3d8bf821878a00b4a785a4122e81/src/acr_map_generator/export/terrain_mesh.py
[exporter]: https://github.com/icq4ever/ACRMapGenerator/blob/a956e4851bda3d8bf821878a00b4a785a4122e81/src/acr_map_generator/export/stage_ir.py
[contract]: https://github.com/icq4ever/ACRMapGenerator/blob/a956e4851bda3d8bf821878a00b4a785a4122e81/builder/docs/stage-ir.md
[setup]: https://github.com/icq4ever/ACRMapGenerator/blob/a956e4851bda3d8bf821878a00b4a785a4122e81/builder/docs/ir-stages.md
[reader]: https://github.com/icq4ever/ACRMapGenerator/blob/a956e4851bda3d8bf821878a00b4a785a4122e81/builder/tools/acr-ref/StageBuild.cs
[glb]: https://github.com/icq4ever/ACRMapGenerator/blob/a956e4851bda3d8bf821878a00b4a785a4122e81/builder/tools/acr-ref/Glb.cs
[fit]: https://github.com/icq4ever/ACRMapGenerator/blob/a956e4851bda3d8bf821878a00b4a785a4122e81/builder/tools/acr-ref/StageFit.cs
[mapping]: https://github.com/icq4ever/ACRMapGenerator/blob/a956e4851bda3d8bf821878a00b4a785a4122e81/builder/tools/acr-mappings/signatures.toml
[materials]: https://github.com/icq4ever/ACRMapGenerator/blob/a956e4851bda3d8bf821878a00b4a785a4122e81/src/acr_map_generator/core/surfaces.py
