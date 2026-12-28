# Surveyed ground around the stage

The first drive exposed the edges of the 12 m roadside strips. The private
builder now gets one triangulated terrain surface around the entire pavement,
including the two end cross-sections. The road-only Stage IR stays unchanged.

## Hakone pilot

Both directions passed the same checks on the reopened GLB before paint.
The figures below use the four sheets in [the route settings](../routes/hakone.toml).

| Check | Result |
| --- | ---: |
| Requested horizontal distance from pavement | 180 m |
| Closest outer edge after clipping to survey | 104.00 m |
| Requested land area excluding road | 385,167 m² |
| Modelled land area excluding road | 347,471 m² |
| Airborne class 2 returns | 7,602,856 |
| Interpolated terrain vertices | 184,582 |
| Terrain triangles | 377,181 |
| Original pavement triangles | 447,304 |
| Road boundary edges attached | 8,706 |
| Shared edges checked | 1,236,383 |
| Interior cracks and maximum seam gap | 0 and 0 m |

Nearest ground returns were 0.106 m from the median sample, 0.357 m at
the 95th percentile and 1.921 m at the most distant sample. Of the new
vertices, 131 were more than 1 m from a return. These distances measure
horizontal data support. Vertical accuracy at those positions remains unknown.

## Repeat the steps for a route

1. Generate the road-only Stage IR. Use the same project name for
   `routes/<project>.toml`, `data/processed/<project>` and `build/<project>`.
   The current survey reader uses FY2019 Virtual Shizuoka airborne Ground
   sheets in JGD2011 Zone VIII, EPSG:6676. It keeps the provider's elevation
   in metres. See [survey credit and vertical reference](../DATA_SOURCES.md).
2. Inspect coverage before adding any sheets. From the project root, run
   the planner on the road-only stage. The second command tries a wider
   area around the forward start. Both commands read local files only.

   ```powershell
   uv run --frozen python -m touge.terrain build/hakone/stage
   uv run --frozen python -m touge.terrain build/hakone/stage --reach 180 --start-radius 545
   ```

   Each tile row gives the overlap with the requested footprint, including
   pavement. The land totals exclude the pavement. A zero byte estimate
   means the cached archive matches the listed size. A null estimate means
   no matching entry was available in the local index. The planner checks
   nominal tile extents. Actual return coverage is checked during meshing.
3. Keep survey choices in the route's `[stage]` table. The settings below
   reproduce the pilot. For a new route, omitting `terrain_tiles` uses the
   sheet IDs in its processed `cloud.json`. Add neighbouring IDs identified
   in step 2 where extra land is needed. Preparation fetches only the
   selected Ground sheets, reusing matching files in the survey cache.

   ```toml
   [stage]
   terrain_tiles = ["08MF8027", "08MF8037", "08MF8038", "08MF8048"]
   terrain_reach_m = 180
   terrain_start_radius_m = 0
   terrain_end_radius_m = 0
   ```

   An endpoint radius larger than the road buffer adds a circle centred
   on that endpoint before survey clipping. Endpoints follow the original
   forward alignment. Stage IDs ending in `Reverse` swap the radii.
   Review the same settings with the planner again after editing.
4. Run the [stage preparation and placement check](ACR.md). Inspect the
   printed sampling and join measurements. The [sampler](../src/touge/terrain.py)
   and [Stage IR adapter](../src/touge/terrain_ir.py) can also be exercised
   on synthetic inputs without the builder.

   ```powershell
   uv run --frozen pytest -q tests/test_terrain.py tests/test_terrain_ir.py
   ```

5. Check the final build's pad footprint, collision and camera views
   separately. On the first Monte Carlo service park trial the target point
   was covered, but only about 24% of its 431 × 206 m rectangular pad had
   terrain underneath. The far corner was about 501 m from the first gate.
   Enlarging a radius alone cannot supply missing sheets. Recheck the pad
   and its surrounding blend whenever the park, orientation or route changes.

## Geometry and failure checks

The sampler constructs the road polygon in local east and north metres.
It intersects the requested land with the union of selected sheet rectangles,
inset by one metre. This leaves one shared surface between nearby bends.
Staggered sample spacing increases from 0.24 m near pavement to 6 m in
the distance. Elevation uses the eight nearest class 2 observations,
weighted by inverse squared horizontal distance with reduced weight for
heights far from the local median. A nearest return more than 10 m away
fails the build. Generic grass physics (`GRS+`) is provisional throughout.

Perimeter vertices come directly from the serialized pavement in east,
elevation, south order. The sampler rounds horizontal coordinates to the
exported float precision before Delaunay triangulation and keeps triangles
whose centres are in the land polygon. The adapter then reopens the GLB,
checks that the expected boundary loops are exact, and requires one
opposite for every other directed edge. Duplicate coordinates, missing
triangles, reversed faces, changed positions and area discrepancies fail
validation before the prepared files are replaced. Tests include a 6 m
radius hairpin, a missing face and a 3 cm displacement on the finish seam.

The outer edge remains finite. Far mountains, vegetation, retaining walls
and specific roadside materials require separate work. The builder may
also reshape terrain under a service park. A clean Stage IR check alone
cannot establish how those changes look or drive.
