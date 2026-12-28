# Roadside rendering in private ACR builds

The [geographic detector](ROADSIDE.md) estimates where a structure might stand and retains its source, confidence, station range and height. [Private preparation](../integrations/prepare_stage.py) passes the resolved inventory to [the adapter](../integrations/roadside.py) after tree placement. The adapter places original geometry and textures only on lines marked for preview. **The structures have no collision.** A visible barrier cannot yet stop the car.

## What informed the design

- In the [Hakone uphill view at 16:20](https://www.youtube.com/watch?v=0tRaf0sMR3g&t=980s) and [16:58](https://www.youtube.com/watch?v=0tRaf0sMR3g&t=1018s), slender pale posts carry several dark parallel cables. The preview chooses four rust-brown bands and octagonal off-white posts spaced up to three metres apart.
- At [16:38](https://www.youtube.com/watch?v=0tRaf0sMR3g&t=998s) and [16:48](https://www.youtube.com/watch?v=0tRaf0sMR3g&t=1008s), the bank has a dark, sloped face with diagonal block joints. The generated masonry uses dark mineral colours, mottling, streaks, scattered pale scuffs and moss near the coping. It has a narrow curb at the toe.
- On the neighbouring [Ashinoko road at 14:46](https://www.youtube.com/watch?v=0tRaf0sMR3g&t=886s), an outside bend shows a light metal beam. The optional beam uses a shaded band on posts at most four metres apart.

These appearances are approximations. The video observations cannot locate individual posts or establish exact cable counts, colours or wall construction. No video frames are used as texture maps. Materials are generated from numerical patterns with a fixed seed and encoded with the pinned builder's [BC1 writer][dds].

## Generation and corrections

Use the [road import workflow](IMPORT.md), then the [private build instructions](ACR.md). Keep edits in `routes/ID.overrides.json` under the full detection ID. A note alone cannot promote an excluded line. Use `preview` to choose whether to render it, `skip` to exclude it from the inventory, or `asset` to switch a visual style within its category. Regenerate before rebuilding.

| Geographic category | Asset | Construction |
| --- | --- | --- |
| `guardrail` | `roadside/guardrail` or `roadside/cable_rail` | Dark cables and pale posts |
| `guardrail` | `roadside/w_beam` | Pale continuous beam with a painted corrugation effect |
| `retaining_wall` | `roadside/retaining_wall` or `roadside/diamond_block` | Sloping concrete panels with diagonal courses, coping, returns and curb |

1. Check the survey frame, the unchanged resolved scenery digest from tree preparation, and the pavement and terrain position digests. Convert each WGS84 line to projected east and north, then to local east, absolute LAS height and south. Both drive directions use the same source positions.
2. Sample the actual ground triangles at each base point. Reject missing support, a ground disagreement above one metre, geometry beyond the 12 m roadside corridor, or a line less than 25 cm from the pavement. Include spans between samples in the pavement check.
3. Build panels spanning approximately four metres along the wall. Each uses its median estimated height, or the manually supplied height. A batter of 0.4 means 40 cm farther into the bank per metre of rise. The facing sits 9 cm toward the road from the inferred toe to keep the texture visible over the terrain. Add laps, a capped curb and short end returns. Check the complete swept footprint of every band for at least 8 cm clearance. The strip renderer deliberately allows tape across roads, so this check happens in Touge.
4. Emit [builder strips][strips] in `stage.json`. Each uses a local rotation to turn a downward extrusion into the measured slope or horizontal coping. The [builder's material pass][materials] assigns a generated texture to each section. Keep `collision.glb` unchanged. A project without tree meshes receives one uninstantiated GLB triangle because the upstream objects reader opens a prototype file even for procedural strips.
5. Inspect `roadside-review.json` inside the private preparation folder for accepted lengths and exclusions. The package wrapper verifies each strip, empty collider list and textured section triangle count. The same check can be run independently.

```powershell
uv run --frozen pytest -q tests/test_roadside_ir.py
uv run --frozen python integrations/roadside.py $prepared $reportFile
```

## Pilot checks

The initial forward preparation accepted 16 cable groups spanning 215.31 m and four wall groups spanning 214.96 m. It generated 95 post bodies, 551 strips and 19,412 two-sided triangles. Seventeen other candidates remained review-only. These figures describe planned visual placement. In-game inspection should check for soil covering the lower cables, visible panel laps, clipping into the bank, floating coping, interrupted rails and over-regular spacing. Preserve real openings when reviewing gaps.

[dds]: https://github.com/icq4ever/ACRMapGenerator/blob/a956e4851bda3d8bf821878a00b4a785a4122e81/src/acr_map_generator/export/dds.py
[strips]: https://github.com/icq4ever/ACRMapGenerator/blob/a956e4851bda3d8bf821878a00b4a785a4122e81/builder/tools/acr-ref/VisualObjects.Strips.cs
[materials]: https://github.com/icq4ever/ACRMapGenerator/blob/a956e4851bda3d8bf821878a00b4a785a4122e81/builder/tools/acr-ref/Visuals.Strips.cs
