# The five buildings beside the toll gates

The [Nagao approach](http://127.0.0.1:8711/growth.html?scene=tour&landmark=0&m=450&yaw=-31&pitch=-7&fov=94&width=982) showed a grey gable with almost invisible windows. The [Minami buildings](http://127.0.0.1:8711/growth.html?scene=tour&landmark=0&m=12650&yaw=-31&pitch=-7&fov=94&width=982) had the same problem in dark slate. Both the Tour and Storm comparisons showed it. The optional `lab-landmark.json` sidecar restores the original project artwork in those three material slots. The local V9 reference remains reproducible.

## Cause and scope

The [building revision](TOLL_NEIGHBOURS.md) changed the model, texture coordinates and artwork. [TollNeighbours.cs](../integrations/TollNeighbours.cs) loads new artwork from the `touge_landmark_v2` subdirectory, then restores the earlier section labels for compatibility. The [V9 preview exporter](../scripts/growth_view.py) resolves those labels to the old files in the parent directory. Each is a 128 × 128 single-material tile, 11,064 bytes. The new model uses a grid of 16 finishes. A glass panel and a painted wall could consequently show much the same colour.

| Display slot | Subject | Original source vertices | Triangles |
| --- | --- | ---: | ---: |
| 22 | Nagao office beyond the foreground gable | 8,432 | 4,124 |
| 23 | Smaller approach gable | 4,878 | 2,354 |
| 24 | Three Minami buildings | 12,640 | 6,076 |

The neighbouring buildings share a single 699,192-byte BC1 atlas with 11 mip levels. Reuse a single texture on the normal material binding for the candidate. Keep the old binding on the reference and when the option is off. Leave slot 35, the actual toll station and raised lettering, alone. Other numeric texture records matched the prepared source files or the separately registered lake and vista. This check does not certify the appearance of every other material.

## Origin and checks

The source is the project’s [procedural facade palette](../integrations/toll_facades.py). It generates its own colours, grain, ribs, glass, shutter bands and shade from seed 70570105. The [station evidence review](TOLL_NEIGHBOURS.md) distinguishes roof measurements and inferred features. No reference photograph, game texture or survey archive is embedded here. The [native converter](../integrations/toll_neighbours_native.py) compensates for a 1.5 linear colour gain in the target material before encoding. The exact atlas may look darker when sampled directly in the viewer. Review this separately from the material assignment.

The [sidecar generator](../integrations/sky_landmark.py) checks the signed V9 index, Detailed display mesh, building receipt, original palette, all three previous textures and all three copies of the replacement. It compares every UV pair and triangle index to the original house stream. No triangle crosses a palette boundary. It reconstructs the existing display partition on the same local east, north, up lattice, with heights relative to the registered LAS origin, then checks every affected V9 vertex and index buffer byte for byte. No placement, mesh, survey, collision, game or package data changes.

At 450 m, a 982 × 552 camera with −31° yaw, −7° pitch, 94° horizontal field of view, −1.45 m lateral offset and 1.4 m eye height gives the following CPU sample checks. Each point uses a ray through the pixel centre in the top-left coordinate system. These are nearest level-zero RGB texels before filtering, weather and lighting, not predicted screenshot colours.

| Pixel | Surface | Old RGB | Restored RGB |
| --- | --- | --- | --- |
| 110, 116 | Gable roof | 173, 170, 156 | 57, 69, 74 |
| 258, 239 | Gable glass | 162, 159, 145 | 21, 33, 38 |
| 613, 211 | Office mortar | 142, 94, 76 | 167, 163, 142 |

## Local reproduction

Use the registered private Detailed mesh, V9 packets and approved building render directory. The optional `--render` argument selects another copy of the same checked inputs. The output stays under `.work/skyline/lab/landmark/`. Existing different files are refused. The test fixtures require no private files.

```sh
uv run --frozen python -m integrations.sky_landmark
uv run --frozen pytest -q tests/test_sky_landmark.py
```

| Output | SHA-256 |
| --- | --- |
| `lab-landmark.json` | `efb994a55fd7d3b33806246d489274b72384863ec208d670f5b1c482d3a6b223` |
| Shared DDS | `2db26e3a4fa8f9d0d7e7a1458708c0d1e9fe3a21ff033fdd3b84aa8986e905e7` |

For visual review, set `landmark=1`. Compare both sides of [Nagao at 450 m](http://127.0.0.1:8711/growth.html?scene=tour&landmark=1&m=450&yaw=-31&pitch=-7&fov=94&width=982) and the left at [Minami, 12,650 m](http://127.0.0.1:8711/growth.html?scene=tour&landmark=1&m=12650&yaw=-31&pitch=-7&fov=94&width=982) and [12,700 m](http://127.0.0.1:8711/growth.html?scene=tour&landmark=1&m=12700&yaw=-31&pitch=-7&fov=94&width=982). Check off, on, off again and the split view. Keep shadow draws, geometry counts, plants and the gate lettering unchanged. At shared minute 10 of the [travelling shower](SKY_FRONT.md) the Nagao gate is only just getting damp. Compare minute 21 as well before assessing the wet surface. A viewer comparison alone does not establish in-game appearance.
