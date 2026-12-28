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
The optional cover check fails when the model cannot reproduce both counts or
a removed face extends beyond the survey. A discrepancy requires review of the
actual ground footprint and upstream configuration before interpreting the result.
