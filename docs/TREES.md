# Surveyed canopy in the private stage

The pilot survey yielded 261 canopy peaks. With the wider surveyed terrain,
the forward Stage IR accepted **235 visual placements** across 13 tree
templates and excluded 26 near pavement. A root under a crown peak is an
estimate. The survey does not establish trunk position, species or whether
every peak represents an individual tree. These placements have no collision.

## Repeat for a route

1. Generate the route normally. The [scenery detector](../src/touge/scenery.py)
   reads the cropped airborne survey, excludes mapped buildings where available
   and finds local canopy maxima on a 1 m grid. Read [data sources](../DATA_SOURCES.md)
   before changing inputs. The projection for this provider is EPSG:6676.
2. Review `data/processed/<route>/scenery.geojson` against the survey. The
   matching `scenery.sqlite` retains observations before corrections. Record
   corrections under stable feature IDs in `routes/<route>.overrides.json`.
   For example, to exclude a reviewed false positive, use its actual ID in
   place of this example.

   ```json
   {
     "lp/peak/123/-456": {
       "skip": true,
       "note": "Two peaks on the same crown"
     }
   }
   ```

3. Rebuild the resolved collection with `uv run --frozen touge scenery --project hakone`
   for this pilot. Replace the project name for another route. Rebuild after
   changing the crop, map layers or overrides, including deleted overrides.
   The importer checks input timestamps, compares saved patches and reconciles
   each resolved observation against the database. Investigate unmatched IDs.
4. Follow [private stage preparation](ACR.md). After terrain and paint,
   [add_trees](../integrations/trees.py) reads the prepared collision mesh and
   its position checksums. It accepts only `lp/peak/` detections from the
   airborne survey. It excludes procedural proposals, unmeasured OSM points
   and any other feature sources. The menu renderer picks up the accumulated
   stage credits, including vegetation attribution where applicable.
5. In the prepared directory, inspect `tree-review.json` for each peak's
   `id`, `status`, confidence and override flag. Accepted records include
   placement ID, template, IR coordinates and conservative pavement clearance.
   `stage.json` contains status totals in `validation.trees`. The only geometry
   written by this helper is `render/objects.glb`, a set of locally generated
   cylinder and cone preview shapes. Keep the prepared directory private.

## Placement decisions

| Check | Rule |
| --- | --- |
| Position | Convert WGS84 longitude and latitude to easting and northing. Stage X is east minus origin east. Z is origin north minus north. |
| Elevation | Interpolate Y on the containing terrain triangle and sink the root 0.10 m. Skip gaps and differences over 3 m from the observed ground estimate. This threshold is a consistency check. |
| Appearance | The pinned [catalogue][catalogue] provides temperate broadleaf stand-ins for generic trees and conifers for plantations. Choose by height and available crown diameter, scaling uniformly by 0.55–1.75. |
| Rotation | Use a corrected heading when set, otherwise a repeatable angle from the feature ID. |
| Road | Keep the larger of estimated crown radius and scaled template half-diagonal at least 1 m from the actual pavement polygon. Never relocate a peak to force clearance. |
| Service park | Keep that entire radius within 44 m of at least one gate point. The pinned [park fitter][park] keeps every gate point at least 50 m from the pad. That leaves at least 6 m for the [builder's 5 m exclusion and elevation adjustment][settle]. The builder changes root elevations in the surrounding blend. |

The geographic observations stay independent of the game. In the private
Stage IR each placement uses an `acr_render` reference and a `decor` template
with no collision shapes. The builder resolves the references locally. Sparse
areas beyond the survey crop will remain empty.

## Verification

Run `uv run --frozen pytest tests/test_trees.py -q` for the offline checks.
The package wrapper runs the following check with the prepared stage and its
own private JSON report.

```powershell
uv run --frozen python integrations/trees.py $prepared $reportFile
```

The [builder's decor report][decor] must account for every accepted instance
by reference, with zero exported decor geometry bytes. A rejection, copied
mesh or missing report fails the check. An offline report cannot confirm
visual appearance in the game. Inspect road clearance, floating roots, the
park and visible gaps in a local driving session before treating them as
verified. Keep all gameplay assets and outputs outside Git.

## Local map

The first timed drive contained no trees. Two revised private packages passed verification with **235 placements using 13 models**. The same 26 other crowns failed clearance in both directions. These trees are visual approximations. The location of the highest return may differ from the trunk.

After a successful forward pilot package, use its matching paths from the build log.

```powershell
uv run --frozen python integrations/local_demo.py $prepared $reportFile
```

This copies local menu art, [roadside evidence](ROADSIDE_IR.md) and a compact list of placement decisions into the ignored site output. The [tree map](http://127.0.0.1:8711/scenery.html?category=tree) checks the scenery digest before showing results. Green indicates a placed visual tree and orange indicates an exclusion. Keep the full stage and game report private.

[catalogue]: https://github.com/icq4ever/ACRMapGenerator/blob/a956e4851bda3d8bf821878a00b4a785a4122e81/src/acr_map_generator/export/game_assets.py
[park]: https://github.com/icq4ever/ACRMapGenerator/blob/a956e4851bda3d8bf821878a00b4a785a4122e81/builder/tools/acr-ref/ServicePark.cs
[settle]: https://github.com/icq4ever/ACRMapGenerator/blob/a956e4851bda3d8bf821878a00b4a785a4122e81/builder/tools/acr-ref/ServiceParkObjects.cs
[decor]: https://github.com/icq4ever/ACRMapGenerator/blob/a956e4851bda3d8bf821878a00b4a785a4122e81/builder/tools/acr-ref/VisualObjects.Decor.cs
