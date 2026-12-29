# Optional compact terrain refinement

The full collision mesh and the compact display mesh can share every retained point and still disagree inside a face. A diagonal across a steep embankment can cut through the surface on the other side. The guard checks both meshes at the same east and north coordinates, then subdivides selected display edges. It never writes the road, collision mesh, paint, survey or scenery records.

## Integration

Add `-TerrainGuard` to a private `-CompactSurface` build. Omit it on a fresh build to restore the original compact surface. Recreate the planting plan from the unplanted control after any terrain change. A valid control needs all dependent layers, including the paving and drains. The equivalent Python call is `visual_grid.prepare(target, folder, guard=True)`. This runs the following after `_terrain` and before `_encode`.

```python
from . import terrain_guard

terrain, triangles, terrain_stats = terrain_guard.refine(
    display, land, faces, old_edge, outer_count, terrain, triangles, terrain_stats
)
```

Inputs are the compact pavement grid, full terrain and faces, original rim and outer ring lengths, then the three outputs of `_terrain`. All GLB positions use local east, original survey height and local south in metres. The returned terrain arrays are for the display primitive `GRS+` only. The original pavement and outer ring remain fixed. Check `terrain.guard` in `render/touge_surface.json`.

1. Find nonshared edges of faces with a vertex within 3 m of an original road rim point. Compare the two interpolated heights at projected crossings. Report crossings within 2.5 m using the closer of the two segments at the nearest rim point.
2. If an initial crossing exceeds 25 cm, check for an isolated patch along a single compact road edge. The source and display must have identical terrain boundaries, and differ in their vertex sets only by one to five omitted pavement rows. Reuse the source triangle pattern, with new terrain support points at the omitted heights 14.5 mm outside the retained chord. This narrow strip leaves room for stable triangles after float32 export. A triangle fan attaches it to the exact shared road edge. Skip patches crossing an additional retained row or changing the outer boundary. Allow at most 4,000 support points.
3. For remaining edges, prioritize the largest disagreement above 10.3 cm. The threshold increases outside 2.65 m. Subdivide both incident triangles together. Reject unsafe splits near endpoints and thin or excessively steep children. Where necessary, reduce a new point's vertical correction. Keep every established vertex fixed.
4. Reinsert any dropped source samples that would otherwise exceed the compact height limits. Audit all remaining dropped points, enforce paired edges and a closed interior, and reject increases above 25,000 triangles. The build also rejects an increased count above 20 cm at edge crossings or a worst crossing more than 1 mm worse than before.

The crossing population changes with triangulation. The crossing report excludes parallel edges, compact endpoints and distant faces. Use the separate fixed-position audit below for comparable sample counts. Neither test establishes real-world accuracy.

## Repeat the fixed-position audit

Pass two prepared stage folders to the read-only [shoulder check](../scripts/check_shoulders.py). It checks the surface and collision hashes before comparing both displays against the same road. Keep the original compact control as the second argument. Omit `--control` to audit just one display.

```powershell
uv run --frozen python -m scripts.check_shoulders $refined --control $original
```

These probes sample compact ground before the extra paving and gutter passes.

Every full-resolution pavement row supplies a right and left rim point. Probe along the outward road cross-section from 5 cm to 2.45 m at 10 cm intervals. Check missing counts as well as paired error percentiles. The worst row is zero-based and belongs to the collision grid.

## Skyline scratch replay

The B14 unplanted control had 69,960 pavement rows. Both comparisons covered the same 3,498,000 positions without missing samples. This is an offline geometry test.

| Absolute display versus collision height | Compact | With guard |
| --- | ---: | ---: |
| Fixed probes above 10 cm | 15,108 | 4 |
| Fixed probes above 20 cm | 3,815 | 0 |
| Fixed probe 99th percentile | 6.14 cm | 3.91 cm |
| Worst fixed probe | 102.40 cm | 10.08 cm |
| Crossings above 20 cm | 1,594 / 272,453 | 0 / 291,555 |
| Worst crossing | 126.38 cm | 16.60 cm |
| Ground triangles | 777,349 | 796,391 |

The guard added 9,521 vertices including 1,872 supports in 412 isolated patches and 166 reinstated source points, for 19,042 additional triangles. The 34,002 attachment edges remained paired. The largest discarded-sample errors stayed below 4 cm within 2.5 m and 10 cm within 8 m. At the 12 route blend boundaries, maximum sampled error within 2 m fell from 29.82 to 8.75 cm. No individual boundary's sampled maximum increased.

The first trial used edge subdivision alone. It introduced three errors above 20 cm where the original compact mesh was within 3 mm. They occurred near guide 6966.23 m left and 9947.54–9947.74 m right. The isolated patches reduced those errors to 0.86, 4.21 and 4.22 cm respectively. Keep them as regression sites. Agreement with collision can still come at the expense of agreement with survey. Around 9947.74 m the airborne returns suggest the sharp roadside drop starts farther out than the collision mesh represents.

Rebuild dependent outputs from the new surface hash. In this replay all 47,348 approved apron triangles survived, with 55 separate material changes on review. All 305 gutter triangles, the 65-face paint mask and the 502 marker plans matched the control. The additional 632 centre dash faces validated with zero open interior edges. All 3,393 static tree centres retained their heights. Six of 1,416 native planting sites changed height by more than 0.1 mm, including a 15.69 cm rise. Regenerate the native planting plan and check ground contact. Resample rails too. On a 5 cm interval check, bottom cable burial increased from 147.41 to 148.61 m and top burial from 13.73 to 13.98 m. One buried post remained.

The steep left bank near guide 5597 m illustrates a separate limit. Airborne ground returns show a depressed channel and a steep face. Both meshes bridge much of the depression. Preserving the collision surface cannot recreate missing measured relief. Keep the channel and uncertain rail classifications open for a separate survey review. See [survey provenance and limitations](../DATA_SOURCES.md).

## Inspect the paired builds

Regenerate the [local comparison](http://127.0.0.1:8711/shoulders.html) from the original Build 18 and Build 19 manifests after publishing both private previews. The archive checks bind this page to those builds. The slider reports signed differences from the collision surface. A lower visible surface has a negative gap.

```powershell
uv run --frozen python scripts/shoulder_profiles.py $build18 $build19
```

See [wheel contact](WHEEL_CONTACT.md) for the rigid tyre experiment and [package comparisons](COMPARE_STAGES.md) for separate checks on gameplay and materials.
