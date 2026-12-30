# Survey to stage

## Coordinate contract

The route input is one simple WGS84 LineString ordered in the direction of travel. Use longitude, latitude. The Virtual Shizuoka provider converts it once to projected east and north metres in EPSG:6676 with explicit XY ordering. The older FY2019 LAS heights are preserved. Survey grid sheets are 400 m east by 300 m north. Japanese sheet numbering increases south and east.

The mesh uses a local east, north, up frame with its first centre vertex as origin. The original vector travels with the arrays. The Stage IR adapter emits east, absolute elevation, south in metres and records horizontal origin. Reversing the short two-way section reverses station and transverse indices together. This preserves winding, reverses grade and signed crossfall, and rebuilds all timing. Each export has a separate path. The divided Kojiri junction needs a different route for northbound travel.

## Data flow

1. [Route assembly](scripts/osm_route.py) checks OSM way connectivity at shared nodes and the order of named landmarks. A separate [GSI check](scripts/check_gsi.py) measures agreement with Japanese toll-road lines.
2. [Survey provider](src/touge/survey.py) intersects the actual alignment with the national sheet grid. It caches S3 inventories and reads the required ZIP members in chunks of 350,000 LAS records. Bounding boxes and a nearest-station query limit the working cloud. The Hakone pilot spans three tiles. The eight-tile batch limit bounds memory.
3. [Road reconstruction](src/touge/road.py) samples the orthophotos on normals at 0.5 m intervals. It scores colour and local contrast, traces connected paint ridges with a movement penalty and uses the midpoint between estimated edge lines as a refined guide. A prior favours edges 3.25 m either side of the centre paint when evidence is weak. Smoothing lengths are approximately 3.5 m for the plan and 5 m for width. This gives the first guide. With `refine_width` enabled, [width reconstruction](docs/WIDTH.md) aligns that guide to airborne laser intensity and retraces the outer paint. A separate roadside detector looks for grade breaks, troughs and elevated bands. A bounded fit estimates how far the connected paving extends on each side. Manual edge anchors are tied to the survey frame.
4. Class 2 returns inside the estimated paint span, inset by 12 cm, are separated into fit and test sets by millimetre XY. Each moving window extends 2.5 m either way. Robust least squares model height as a constant plus longitudinal gradient, lateral slope and a quadratic crown. The centre height, slope and crown coefficients are filtered separately. Samples without sufficient support get a flag. Long unsupported spans stop reconstruction. The pipeline does not automatically resolve overpasses, tunnels or multilevel roads.
5. [Mesh generation](src/touge/road.py) follows the fitted arc and samples the analytic cross-section on a single right-to-left lattice. A cell references four existing vertices. It never owns its own corner heights. The default along-road step is at most 0.20 m on the survey axis. The centre of an asymmetric grid can move laterally relative to the survey axis. Timing follows the grid midpoint. The transverse division count is even and fixed for the section, so width changes move the edges without adding T-junctions.
6. [Survey boundary checks](src/touge/seams.py) measure changes to successive height increments. [Stage IR validation](src/touge/acr.py) rereads the exported collision GLB, pairs all internal edges, checks indexing, winding, material, gates and timing. See [validation](VALIDATION.md).
7. [Scenery](src/touge/scenery.py) writes independent WGS84 detections, scores, source attribution and logical placements. A separate correction file survives regeneration. Video frames have a reserved schema. [Diagnostics](src/touge/diagnostics.py) produce a sampled point cloud, lighter display lattice and reports for the [local site](site/README.md).
8. [Builder preparation](integrations/prepare_stage.py) works in a private copy. It adds draft pace notes, four-sheet terrain for the pilot, in-plane stripe subdivisions, visual tree references and survey cartography. The [wrapper](scripts/build-stage.ps1) validates placement and can verify a private package.
9. [Project setup](src/touge/project.py) plans source sheets offline and records a generation receipt. [Section notes](src/touge/notes.py) preserve review evidence by station frame. Optional human or [skill review](.agents/skills/touge-road-review/SKILL.md) produces drafts. Accepted geometric changes are replayed through the existing width and scenery correction files.

## Local raster projects

A [GeoTIFF project](docs/GEOTIFF.md) stores its `[geotiff]`, `[section]` and `[stage]` settings in `routes/ID.toml`. The CLI selects this path before any Japanese sheet lookup. The [reader](src/touge/dtm.py) interprets the embedded metre grid and samples bounded windows at pixel centres. Missing contributors with positive weight stop the fit. The [road adapter](src/touge/geotiff.py) checks the trace, samples centre heights, proposes a constant-width level cross-section and checks coverage at all grid vertices. The ordinary mesh lattice and Stage IR exporter handle timing, orientation and shared-edge validation.

The receipt binds the local raster, guide, configuration and both exported files. The preview uses projected metres and cumulative distance along the exported forward midpoint. The visual survey, scenery, notes and private builder assume additional Shizuoka evidence and are unavailable for these projects. A [standalone Float32 copy](src/touge/dtm_copy.py) is independent of the road pipeline.

## Why Stage IR

[ACR Map Generator](https://github.com/icq4ever/ACRMapGenerator) provides an existing asset builder. Its registry accepts a [local point provider](integrations/shizuoka.py), verified against the real processor. Intensity alone does not supply the terrain raster its stock fitter consumes. Touge keeps its own road fit to expose the crown, uncertainty and held-out comparison. The narrow adapter boundary also lets the same geometry be examined on a machine without the game. See the [implementation audit](docs/ACR.md).

## Evidence and cache boundaries

| Path | Contents |
| --- | --- |
| `routes/` | Attributed OSM geometry, directed way specification, section configuration and optional human overrides |
| `data/raw/` | Public source responses, index caches, point clouds and orthophotos |
| `data/processed/hakone/` | Crops, road.npz, mesh.npz, review.csv, validation metrics, SQLite, GeoJSON and comparison tables |
| `build/hakone/stage/` and `build/hakone/reverse/` | Local Stage IR v2 and tarmac collision GLB |
| `.work/` | Local tools, reference checkouts and isolated compatibility runs |
| `site/generated/` | Local interactive previews regenerated from survey data |
| `site/reports/` | Small, attributed, reviewable snapshots of the published results |

Surface and scenery provenance differ. Class 2 observations constrain a fitted road. Interpolated stations appear in the missing mask. Paint confidence appears in the per-station review file. Procedural scenery stays in a separate proposals file and cannot change the driving surface. Geographic adapters live outside game code. A new provider needs an appropriate projection, sheet lookup, height convention, point classification and colour or intensity guidance.
