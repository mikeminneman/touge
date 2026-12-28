# Assetto Corsa Rally integration

**Status on 2026-12-28** — Both upstream placement tools accepted the Hakone pilot. The game has never loaded this stage. The build stops before cooking or installation by default.

| Pilot check | Result |
| --- | --- |
| Road captured in the Stage IR | 858.39 m, including a 93.80 m approach and 120.20 m runoff |
| Timed route | 644.39 m, 2 intermediate splits, 85 total gates |
| Collision geometry | 360,528 upward triangles, smooth tarmac |
| Collision grid after GLB export | 180,264 cells, 536,458 shared edges, 0 open interior edges |
| Largest 3D gap between paired edge endpoints | 0 mm |
| Maximum vertical gap at gate centres after GLB export | 0.031 mm, a serialization check only |
| Upstream placement | 132° rotation, 280.7 × 507.3 m footprint, 65.7 m collision height range, fits host bounds |
| Menu specification | Japan, Tarmac, 0.644 km |
| Draft pace notes | 8 tokens including 5 corner calls, pending driver review |

**Start risk.** The launch is on a 7.40% grade. Over 30 m either side the road deviates up to 1.13 m from a straight chord. The [upstream start checks][exporter] prefer under 5% and at most 0.75 m. The selected row improves on the 4.82 m deviation at 80 m. A gentler section around 372 m would shorten the timed stage below 500 m. Check that the countdown triggers and the car stays on the surface before accepting this start.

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

The [wrapper](../scripts/build-stage.ps1) reads `stage.json` and `collision.glb`, then puts a fresh copy with draft pace notes, the spec, and `fit.json` in the printed `.work/acr/checks/<run>` folder. Upstream `uv-fit` reads the GLB. Its messages about missing texture coordinates are expected for collision geometry. The builder computes road UVs from `road_line`. Upstream [stage-fit][fit] can return exit code zero for failed placements, so the wrapper checks the report itself. Its default 9 km threshold flags the planned full route for separate testing.

To repeat the optional provider experiment, use the pinned generator's own environment. This leaves Touge's Python dependencies unchanged.

```powershell
$env:PYTHONPATH = (Resolve-Path src).Path
$env:ACRMG_HOME = Join-Path $PWD ".work/acr/settings"
uv run --project .work/acr/ACRMapGenerator --frozen --with laspy==2.7.0 --with shapely==2.2.0 python integrations/shizuoka.py
```

Read `.work/acr/sample/pointcloud/index.json` and `.work/acr/sample/manifest.json`. The probe registers the provider for that process only. It does not modify the upstream checkout.

### Contract checked against code

[Stage IR v2][contract] uses metres and a right-handed frame. [Touge's exporter](../src/touge/acr.py) maps local east, north, up to east, absolute survey elevation, south. It bakes coordinates into vertices since [Glb.cs][glb] ignores node transforms. The projected origin and WGS84 start locate the road. The surface code `TSD+` resolves to `PM_SurfaceTarmacSmooth` in the [upstream material table][materials].

The [C# reader][reader] needs one crossing per gate and reads the collision bounds, triangle count and material paths. It uses the position of an end-sequence vehicle trigger when supplied, even though the spec lists triggers among ignored fields. Touge places that stop in the runoff. The road grid provides true left and right edge heights at each selected row. Timing, gates and gate-based respawn share the same distance scale. The exporter reopens the GLB to check faces, material, bounds, edge positions, handedness and centre heights. No object collision, roadside mesh, distant terrain or separate render mesh ships in this pilot.

### How the collision seam check works

`validate` reopens the serialized `collision.glb` with vertex merging disabled. For the pilot, 4,293 cross-sections of 43 vertices form a 4,292 × 42 grid of cells. Every triangle edge must lie within one cell. The check pairs the edges in both travel directions, including each diagonal, and confirms both sides reference the same two vertex indices. Only the four outer sides of the strip can have exposed edges. Duplicate vertices, repeated faces, missing faces and unmatched edges fail validation.

`max_shared_gap_m` measures the distance between corresponding endpoints on the two triangles that meet along each edge. A continuous slope can change height by several centimetres from one station to the next while the shared edge still fits exactly. The separate gate test compares every crossing and both edges to the selected mesh row within 1 mm. New exports also save a digest of all float32 positions in `stage.json`, so a changed height between gates fails even if the edited mesh still shares indices.

The [corruption tests](../tests/test_acr.py) rewrite real GLB buffers in temporary folders. They include a 30 mm split on one triangle, an unwelded seam with coincident positions and a 30 mm change to a shared vertex. A valid surface with mixed diagonals and shuffled triangles passes. These checks cover the exported pavement. Survey accuracy, game cooking and wheel contact require separate validation.

## Local packaging remains unverified

The inspected Steam installation was build 26756580. No compatible local mapping was configured and retoc was absent. The [mapping tool metadata][mapping] names an earlier verified build. Packaging needs the legitimate local game, a working matching local mapping and a compatible retoc executable. Consult the [builder's setup notes][setup] for prerequisites. The wrapper does not generate mappings, run the game or alter its installed files.

With those inputs available, the optional command below checks the supplied mapping, stages local templates and requests the additive builder's offline verification. Set the variables to paths on the build PC. The command requires the game and LocalAppData to share a volume for hard links.

```powershell
pwsh -NoProfile -File scripts/build-stage.ps1 -Package -Game $env:ACR_GAME_DIR -Usmap $env:ACR_USMAP -Retoc $env:RETOC
```

The private package destination is `%LOCALAPPDATA%\Touge\builds\<run>\acr\additive\dist`. Keep its contents and mappings local. Nothing has been installed, so no removal is needed. Before the first offline Free Practice test, add a reversible install step with a file receipt and a conflict check for any existing mod registry. Verify countdown, grip, splits, off-road recovery, stop zone and clean removal on that build.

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
