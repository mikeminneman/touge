# Road paint and edge posts

The Hakone pilot uses three continuous painted strips. The two outer strips
follow the [estimated edge lines](WIDTH.md). The centre strip follows the
fitted road axis even when the paved shoulders have different widths.
The pilot assumes 15 cm outer lines and a 20 cm centre line. Those widths,
the uniform material and the continuous pattern still need visual review.
Uncertainty in the fitted positions carries through to the paint.

## Reproduce the finish

1. Regenerate the road mesh and width samples together. [Private stage
   preparation](../integrations/prepare_stage.py) reads `mesh.npz` and
   `road.npz` after checking the [terrain joins](TERRAIN.md). The
   [paint adapter](../src/touge/paint_ir.py) checks the coordinate frame
   and row spans. Reverse runs swap left and right as they reverse the rows.
2. Split existing pavement triangles at the six stripe edges. Each crossing
   uses a shared vertex interpolated on the original edge, preserving
   elevation and banking. Cuts within 5 mm of a grid column snap to that
   column. The two end rows always snap to existing vertices to preserve
   their terrain attachments. A stripe reaching the pavement limit is
   clipped there. The `RoadLine` primitive shares the pavement positions
   and keeps `PM_SurfaceTarmacSmooth` physics.
3. Inspect `validation.paint` in the prepared `stage.json`. The adapter
   reopens the GLB, checks the original pavement vertices and verifies that
   every interior edge has exactly one opposite. Inspect the clipped rows
   for narrow shoulders and possible discontinuities before changing the
   [width estimates](WIDTH.md).
4. During [local packaging](ACR.md), enable `-EdgePosts`. The pinned
   [builder](https://github.com/icq4ever/ACRMapGenerator/blob/a956e4851bda3d8bf821878a00b4a785a4122e81/builder/tools/acr-ref/Visuals.cs#L213-L232)
   creates pairs at selected gate edges. These are procedural visual guides.
   Their positions do not establish the presence of real Japanese delineators
   or guardrails. A hidden placeholder can occupy the post section when
   posts are disabled, so the count matters.
5. Recheck an existing additive report without starting the game or
   rebuilding the stage. Placement-only output lacks the visual material slots.

   ```powershell
   uv run --frozen python -m touge.paint_ir "<path-to-stage-report.json>"
   uv run --frozen pytest -q tests/test_paint_ir.py
   ```

   The check requires positive baked `RoadLine` triangles and a positive
   even post count. It matches the reported section and material lists
   by slot. `terrain:lining_paint` must use `MI_lining_paint`, and
   `posts` must use `MI_posts`.

## First forward build with paint

| Evidence | Result |
| --- | ---: |
| Added pavement vertices | 47,008 |
| Paired interior pavement edges after splitting | 807,627 |
| Rows touching the right / left pavement limit | 352 / 182 |
| Unpainted tarmac triangles | 465,406 |
| Painted triangles in prepared IR and baked report | 75,914 |
| Roadside posts | 30 in 15 pairs |

The report confirms the assigned materials and geometry counts. Check from
the cockpit and replay camera for paint visibility under shadow, gaps through
the tight bend, edge paint obscured by the asphalt transition and posts
intruding into the driving line. Log direction and distance for each finding.
