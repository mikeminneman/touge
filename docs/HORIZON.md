# Regional terrain and Lake Ashi

The Hakone pilot's surveyed terrain ends about 110 m from the road. During stage
preparation a separate visual surface continues out to a 24.576 km square.
The road, shoulders, collision mesh and stage fit remain as built from the survey.

## Where to look

On the forward pilot, look roughly **30° right at 411 m after the timing start**.
Expect a narrow glimpse past a ridge if the vegetation, camera and renderer allow
it. The lake is east and southeast of the route. Even though the shore comes
within about a kilometre of the pilot origin, the estimated opening looks toward
a more distant part of the lake.

| Forward pilot measurement | Estimate |
| --- | --- |
| Road midpoint chainage from the survey start | 590.04 m |
| Timing start on that same line | 178.96 m |
| Grid heading, clockwise from north | 96.15° |
| Grid bearings to the 9 unobstructed water samples | 126.07°–129.57° |
| Relative azimuth, positive to the driver's right | +29.92° to +33.42° |
| Horizontal range | 5.238–6.138 km |
| Positions with a possible view | 21 of 87, between 470 and 670 m survey chainage |

The audit converts Stage IR coordinates in metres to east, north, elevation as
`[x, -z, y]`. The origin is E 43047.205 m, N −84760.753 m in JGD2011 Japan
Plane Rectangular CS VIII (EPSG:6676). Add those offsets before inverse projection.
As an independent direction check at approximately 138.974462° E, 35.232807° N,
ellipsoidal azimuths on GRS80 are 96.42° ahead and 126.34°–129.84° to those
targets. The small change from grid north cancels in the relative angle.
The builder's subsequent rigid rotation and translation apply to all layers.

Every 10 m we sample the road midpoint 1.2 m above the surface, using up to
four road rows either side to estimate heading. We trace to 222 targets on a
180 m projected grid clipped to the lake. Sample spacing is 1 m for the first
100 m, 2 m to 400 m and 8 m beyond. The test uses the surveyed ground for
the first 400 m and the prepared regional triangles for the full distance.
Small features can fall between samples. This is a terrain-only sightline
estimate. It excludes roadside objects, foliage, weather, draw distance and
the driver's field of view. In-game visibility needs a drive or replay check.

## Inputs and reuse

* [Mapzen Terrain Tiles](https://registry.opendata.aws/terrain-tiles/), accessed
  2026-12-28. SRTM data courtesy of the U.S. Geological Survey.
  [Source attribution and public domain terms](https://github.com/tilezen/joerd/blob/master/docs/attribution.md).
  The pilot uses 16 Terrarium tiles at zoom 12, x 3627–3630 and y 1617–1620.
  The importer shares the dashboard's local `.work/relief` cache. It retrieves
  missing tiles from the public AWS bucket, caps a request at 25 tiles and
  records SHA-256 digests in the prepared stage's `validation.horizon` metadata.
  Keep this local cache to reproduce an exact input set.
* [Lake Ashi, relation 10349338](https://www.openstreetmap.org/relation/10349338),
  [© OpenStreetMap contributors](https://www.openstreetmap.org/copyright).
  The derived [lake polygon](../routes/hakone.lake.geojson) is available under
  [ODbL 1.0](https://opendatacommons.org/licenses/odbl/1-0/). The project's
  [Overpass inventory](../scripts/fetch_features.py) included the full relation
  at 2026-12-28 21:13:52 UTC. The five outer ways were joined by their shared
  endpoints in longitude, latitude order. Member IDs and the KSJ2 source tag
  are preserved in the feature. The 723 m elevation tag supplies a nominal
  water level. The projected polygon covers about 7.0434 km².
* The coarse terrain and mapped lake height are used as approximate heights
  above sea level. No vertical datum transformation to the survey has been
  established for them. They do not supply road elevations or width evidence.
* Contains modified Copernicus Sentinel data 2023. The
  [pilot manifest](../routes/hakone.satellite.json) selects two neighbouring
  10 m Sentinel-2 L2A true-colour scenes from the same 17 May 2023 overpass.
  [Copernicus Sentinel terms](https://ewds.climate.copernicus.eu/licences/ec-sentinel).
  The [source adapter](../src/touge/satellite.py) reads the needed windows via
  Earth Search, checks the pixel hashes, balances overlapping colours and
  softens contrast. The source includes the original sunlight and shade.
  Of 1,809,000 cells on the 20 m quality grid, 163 needed nearby replacement.
  The maximum fill distance was 28.28 m. The satellite layer contributes
  colour only.

For another route in the supported survey frame, provide one valid WGS84
Polygon Feature at `routes/<route-id>.lake.geojson` with `water` set to
`lake`, a finite `elevation_m`, `attribution`, `source` and `license`.
Review coverage, elevations and permissions for the new location first.
The route file opts into both layers. Leave it absent to skip the regional
pass. This adapter currently requires a surveyed TIN, a lake more than 250 m
from that ground and at least 100 m inside the regional domain.

## Geometry and seam checks

[Regional sampling](../src/touge/horizon.py) interpolates across tile boundaries
at pixel centres. The importer triangulates a single set of points with 8, 16,
32 and 96 m spacing at increasing radii, plus survey and shoreline samples.
A finer grid near the survey supports the transition. Source pixels are still
about 31 m across here. A 500 m downward skirt closes the distant perimeter.

The prepared mesh copies all 689 survey rim positions exactly and requires
faces on both sides of each rim edge. An inset loop 6 m inside the rim gives
the builder room to overlap. The 5th, 50th and 95th percentiles of surveyed
height minus DEM height here are −15.191, −3.564 and +9.926 m. A weighted
local residual fades to zero over 120 m on the regional mesh only.
This procedure leaves the measured terrain unchanged.

The [stage adapter](../integrations/horizon.py) creates a shallow visual basin,
densifies the banks, and places 309 horizontal, double-sided strips under the
shoreline. The material uses an original seeded wind-streak texture. This
provides 1,236 water triangles with static shading. No bathymetry was inferred.
The water strips use a scale of one, a +90° rotation about local X and a
translation back to the selected gate pivot. The builder applies the same
stage placement to both the resulting water vertices and the terrain.

The pinned [upstream cover pass](https://github.com/icq4ever/ACRMapGenerator/blob/a956e4851bda3d8bf821878a00b4a785a4122e81/builder/tools/acr-ref/Visuals.VistaCover.cs)
removes triangles hidden under drawn ground and lowers covered vertices by 1 m.
The private pilot report retained 302,999 of 303,322 triangles. A separate
replay using the report's placement, 1 m cell centres and 3 m triangle samples
matched **323 culled faces and 858 lowered vertices**. The estimated culled
footprint outside the survey was **0 m²**. All three triangles spanning small
concavities on the outside survived. Of the 689 shared rim vertices, 337 were
lowered in the visual layer. A distant vertical lip remains possible. The audit
models the outer polygon as filled and checks aggregate counts against the
report. It cannot recover individual final triangles or certify the game render.
The report's `gap_vertices` are points on the backdrop where the host bounds
contain no nearer drawn terrain. They are not a count of open mesh edges.

## Why Drive 03 showed roads across the hills

The private package report's last material was `MI_Terrain9MatBlend1001`.
The pinned [visual settings](https://github.com/icq4ever/ACRMapGenerator/blob/a956e4851bda3d8bf821878a00b4a785a4122e81/builder/config/visuals.toml#L151)
point that material at the Wales S4 Hafren South environment. The
[producer path](https://github.com/icq4ever/ACRMapGenerator/blob/a956e4851bda3d8bf821878a00b4a785a4122e81/builder/tools/acr-ref/Visuals.cs#L427)
assigned it to the Hakone regional surface and generated coordinates from
the placed game-world axes at 40 m per repeat. Any UVs supplied in the
original GLB were ignored. The reported host material explains the apparent
photographic fields and tracks at odds with the local relief. The underlying
host images were neither inspected nor extracted for reconstruction.

### Binding the correct surface colour

The upstream switch for a custom vista also enables a texture mode incompatible
with native ground. The [private compiler adapter](../integrations/horizon_builder.py)
therefore builds a fresh copy of the pinned `acr-ref` source under the local
build's private work folder. It checks the SHA-256 of UTF-8, LF-normalized
`Visuals.cs` and requires three unique code locations. It enables GLB UV
reading, uses the producer's first UV channel and binds the producer's DDS
through the existing material writer. The rest of the stage, including ground
materials, geometry, camera placement and culling, follows the normal path.
The checkout stays untouched. The regular additive wrapper uses the already
published tools for that build only. Changes to the upstream source require
review before updating the hash.

The [colour generator](../src/touge/horizon.py) gives each vertex one UV
pair before any placement. East increases U and south increases V. Each
axis uses a continuous inverse hyperbolic sine scale with a 500 m parameter
about the terrain midpoint. This makes the 2,048 × 2,048 atlas about 1.92 m
per texel near the middle and 47 m at the perimeter. The sampling interval
describes storage density. It does not improve the input resolution. A small
border isolates the surface from texture wrapping. All faces share the same
coordinates at their vertices. The shader handles lighting.

The cover diagnostic also estimates the cost of storing each UV as a
half-precision float on the GPU. It compares the projected centre of each
upward triangle with the point recovered from its interpolated UVs.
In the pilot, the 95th percentile horizontal error is 0.88 m in the central
1,024 m square, 1.74 m in the next band, 4.94 m between 1,024 and 4,096 m
from the centre, and 13.82 m beyond. Band radii use the larger of the east
and north offsets. These are texture sampling estimates, independent of
survey accuracy and mesh geometry.

For a route with a reviewed satellite source, the importer samples its RGB
at inverse-mapped texel centres in absolute EPSG:6676 east, north metres.
Colour blends from procedural grass and rock at the survey boundary to the
imagery 60 m outward. The mapped lake still gets its own water surface
and a dark basin underneath. When no source is configured, seeded synthetic
woodland, grass and exposed rock fill the entire texture using local slope
and distance from the survey. This fallback is an artistic estimate of cover.
The stage records `atlas_source`, `albedo_sha256`, projected bounds, source
credit and any supplied source metadata. The north-up local overview
`render/touge_vista.png` resamples the compressed DDS back to a rectangular
map. It shows the surface colour without game lighting or the water overlay.

## Reproduce the diagnostics

Run the [stage preparation workflow](ACR.md). Use the prepared stage directory
and matching private report from one invocation of `scripts/build-stage.ps1
-Package`. Only the sightline check can run with preparation alone.

```powershell
$prepared = ".work/acr/checks/<check-id>/ir/TougeHakonePilot"
$report = "$env:LOCALAPPDATA/Touge/builds/<build-id>/acr/additive/stage-tougehakonepilot.report.json"
uv run --frozen python integrations/horizon.py $prepared --sightlines
uv run --frozen python integrations/horizon.py $prepared $report
uv run --frozen python integrations/horizon.py $prepared $report --cover-check
uv run --frozen pytest -q tests/test_horizon.py
```

The regular report check accounts for all faces and the textured water strips.
It also checks for the generated `MI_touge_vista`, the submitted DDS digest
and `TEXCOORD_0`, rejecting the old host projection. The optional cover
check opens the GLB, checks every UV and verifies the two files' digests.
It fails when the model cannot reproduce both counts or
a removed face extends beyond the survey. A discrepancy requires review of the
actual ground footprint and upstream configuration before interpreting the result.

## Water sightlines along the full stage

The [Lake Ashi chart](http://127.0.0.1:8711/lake.html?b=14) reads a numbered private visual archive and the matching ride. The camera follows the fitted road at roughly 10 m intervals. Open a selected guide station in the archived scene to compare what the driver sees with the view turned towards the average visible direction.

```powershell
node scripts/lake_views.mjs skyline b14 site/generated/projects/skyline/lake-b14.json
node --test site/lake.test.mjs
```

Choose a fresh filename for a new archive. The script checks the origin, frame and individual mesh hashes. Finite, two-sided rays run from each eye to a 100 m grid on the triangulated lake. The first test includes road and terrain. Then add markers, cables, buildings and fixtures, followed by distant crowns, trees and low plants. The last count applies an 81° horizontal lens in a 16∶9 frame with a 6° downward tilt relative to road grade. The eye is 1.4 m above the road midpoint height and 1.45 m left of centre. These are viewer coordinates and proxies. The earlier Python `--sightlines` check uses bare terrain and a separate 180 m grid.

In Build 14, 288 of 1,346 cameras had an opening to at least one water sample through terrain alone, 286 after structures and 274 after vegetation. Only 90 had water inside the forward lens. At guide 11,690.553 m, 130 samples fell inside that lens. At 13,792.567 m, 529 were visible but all required looking away from the forward direction. Counts are samples, not the fraction of the screen filled by water. Visible area in the game depends on the actual camera, native foliage, weather, rasterization and draw distance.
