# Milestones

[Open the local board](http://127.0.0.1:8711/#board) after starting the [dashboard](site/README.md). Each milestone contains epics, stories and checkable tasks. A task count measures completed items, not effort or confidence.

| Milestone | Current evidence | Exit condition |
| --- | --- | --- |
| [1 · Survey](http://127.0.0.1:8711/#m/1) | Inspectable 3D data, route files, tile inventory and mobile check | Pilot survey complete. Preserve the caveat on absolute vertical accuracy. |
| [2 · Road mesh](http://127.0.0.1:8711/#m/2) | [Width review](docs/WIDTH.md), measured profiles and a shared lattice with zero interior gaps | Pilot mesh and uncertainty audit complete. Independent pavement-width checks remain open where reference data is unavailable. |
| [3 · First drive](http://127.0.0.1:8711/#m/3) | Timed Free Practice finish in 27.045 s. Both splits triggered. Six files removed | First drive achieved. Listen for crowded calls and test off-road recovery on a future pass. |
| [4 · Both Skylines](http://127.0.0.1:8711/#m/4) | [One southbound surface](docs/JUNCTIONS.md) connects six surveys and five lane paths. [Ride the full road](http://127.0.0.1:8711/pass.html?project=skyline) or [inspect a toll lane](http://127.0.0.1:8711/skylines.html?m=749). The 13.597 km timed stage passed private package checks. | Check roadside posts, rendering cost, service area and toll passage. Verify gutter covers and source disagreement. Measure performance and recovery in a complete drive. |
| [5 · Reuse](http://127.0.0.1:8711/#m/5) | [Route importer](docs/IMPORT.md), separate review pages, benchmark, reverse pilot, [GeoTIFF tools](docs/GEOTIFF.md) and [Blackboards](docs/BLACKBOARDS.md) | Process a second Japanese mountain road with configuration alone and verify attribution, geometry and timings. Check the Manx road against independent horizontal and vertical control. |

## Next experiments

- **After Drive 04.** Compare the [ridge colour studies](docs/STAGE_PREVIEW.md), check the material transfer in game and inspect low vegetation behind the cables. Fix the buried terminal near 362 m and test additional supports before changing cable spans. Inspect the seven openings against registered evidence. The possible view of Lake Ashi remains open.
- **Independent width control.** Find georeferenced measurements of both pavement edges, prioritizing 252–258 m, the wide section near 290 m and the bends around 690–790 m. Compare distances along the same survey normals and keep the sign of each edge's residual. Do not use junction stripes as pilot ground truth.
- **Build reproducibility.** Compare the private builder's container ordering and metadata between runs. Road and prepared stage files matched on this PC. Tests on another machine are outstanding.
