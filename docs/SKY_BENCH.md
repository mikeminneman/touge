# Southern wall bench at 13.15 km

**Local preview only.** The displayed ground may lie 714 mm below or 82 mm above the unchanged collision surface. Keep the discrepancy warning and all existing flags. No drive or installation is certified.

This option replaces the [rubble comparison](SKY_RUBBLE.md) at the left wall from 13141.576 to 13157.041 timed metres. The photographed appearance and route association remain a hypothesis as described in [the civil survey](SKY_CIVIL_EDGE.md). No new reference media were used. Both walls, including the joint UVs, remain byte-identical to rubble. Only the soil beside the second wall and the heights of 30 existing grass patches change relative to that option.

## Survey and fit

FY2019 class 2 ground returns show a low shelf beside the masonry and a rise towards the deck. Median heights relative to the fitted foot at 0.55, 0.65, 0.75 and 0.90 m out are 29, 115, 248 and 343 mm. Each sample band is 100 mm wide and has at least 12 training returns. The fit excludes every fourth half-metre stretch. The shelf comparison uses the same 29 withheld points as rubble, between 190 and 410 mm from the reference. The outer slope and the 12–52 mm rise immediately beside the wall are interpolated design choices. No drainage geometry is inferred.

The earlier study left peaks where entire ground faces beneath grass were fixed. The bench adds shared splits 0.59 and 0.75 m out and solves for downward movement of terrain vertices and plant pivots together. Hold all road vertices, the crest, the high bank and the original plan lattice. Only complete triangles inside the closed core can carry a near-vertical return. Elsewhere use twelve slope limits with a nominal 56° bound or the prior steeper grade. The actual exposed angles after rounding are 28.9° median, 57.4° p90 and 74.3° peak. These describe display geometry.

| Measurement | Rubble | Bench |
| --- | ---: | ---: |
| Median absolute error on withheld points | 259 mm | 30 mm |
| 90th percentile error | 561 mm | 87 mm |
| Minimum visible wall height | 417 mm | 765 mm |
| Median local variation of visible height | 170 mm | 27 mm |
| Minimum foundation cover | 172 mm | 162 mm |
| First hits on stone at 13150 m, yaw −31° | 16471 | 19936 |

Keep the 700 mm nominal cut limit. A deeper exploratory fit increased the collision discrepancy to 1.13 m with little benefit on the withheld shelf. The accepted preview reaches 700.32 mm down and 0.31 mm up relative to V9 after float32 projection. Camera checks at 13130, 13142, 13147, 13150, 13155, 13165 and 13170 m show more stone with no lost pavement, marker or open pixels. These mesh checks omit plant shading.

## Registration

Choose **one** of stone, rubble and bench in cell `25_-66`. Pair bench with the 30 root changes atomically and use the same optional masonry shader gate as rubble. Suppress this option if the proposal layer or either payload is missing. Restore the original cell and untouched vegetation bytes on deselection. Never mutate the base cache.

The V9 control is `bceeb93f22d4a11d`, frame `a4d5ebe7fbf8424ccc68`. Coordinates are local east, north, up in metres. Add 43072.8238889594 and −82134.17447920142 for EPSG 6676 east and north, 907.9273217012517 for original LAS height. The z field is a replacement local height. Read the private registration in `.work/skyline/lab/civil-edge/bench/`.

| Resource | SHA-256 |
| --- | --- |
| index.json | `f03a9e764509a36225396e6a824a6e04ebb1a3606bccf273850ddd586b5d76ce` |
| survey.json | `eb80638089a2f879ff9e69333f88eb66ec5067b02ca9137ee213902cc671abe5` |
| roots.json | `9779d52526dd49e199701eb5743a04d953760b69df50249b1571a3114fa15f36` |
| Geometry, digest plus .bin | `da661491f5ec674c0806288bf3460b23d47c0177e10773f2b030fa10cc6e1c88` |
| Original compressed low proposal | `582a60b7598ae74d0ba1a9555d92cc998b871e282f39619c708b518650643cd5` |
| Original raw proposal | `0af5593387c311ae68b9b7a0e2313cdf13e8bda021be6efd752d82c7c1e55be1` |
| Revised raw proposal | `25151e7530b6170441f1b7cdc70918249511fd2a1ac46438abccbb9b8cf9c0e1` |

The geometry payload is 863284 compressed bytes with 28-byte vertices. Relative to stone, slot 1 replaces 155 faces with 3665, slot 12 replaces 176 with 3526. The total increase is 6860 triangles over stone and 2284 over rubble. The 119 outer edges and all original plan points persist, with 3430 shared split positions. No affected face reaches a metre from the line. The largest calculated sliver displacement under an edge is 0.0695 mm. Road, deck and paint projections show zero change.

## Plant ownership and checks

Only the V9 proposal low file above changes. Keep its 10505 records, order and 36-byte stride. Validate each zero-based `row`, `seed`, `model`, `x`, `y` and `old` against the original. Replace only the little-endian float32 at byte `36 * row + 8` with `z`. The exact rows are 7290, 7335, 9391–9413 and 9473–9477, inclusive. They comprise 20 Skirt (26) and 10 Straw (28). Preserve byte 31, including all legacy flags. No habitat, stock, tree or sector transform moves. Row 9414 is outside the work. Row 9525 stays fixed on a re-triangulated plane. Its centre differs by 0.000027 mm after rounding. All other protected centres are identical and every stationary envelope remains within 0.143 mm including its 35 mm buffer.

The 30 moves lower pivots by 4.50–499.30 mm, median 112.75 mm. Traverse all 390 distinct basal segments shared by three LODs. Check both ends and every terrain crossing. The 4602 samples are 8–102 mm under soil, and the lowest maximum visible rise across all patches and detail levels is 47.8 mm. The original mat kit contributes 2460 triangles across levels. Their horizontal positions are identical with 70 mm to the edge, 120 mm to deck and 93 mm to the convex driving corridor. The separate optional tuft geometry requires its own contact replay.

Of 106249 registered sightlines, zero hit the mats at either 0 or 250 mm tolerance. Ground contacts retain the original 101 direct and 130 padded IDs. The earlier wall tests and road clearance stand because the masonry bytes are identical.

## Reproduction

Use the frozen environment and original private V9, matched Detailed sources, survey and registered [stone](SKY_CIVIL_EDGE.md) and [rubble](SKY_RUBBLE.md) packets. Run the non-writing replay on an active comparison. To regenerate in a separate matching workspace omit `--verify`.

```powershell
.work/tools/uv.exe run --frozen python -B -m integrations.sky_bench --verify
.work/tools/uv.exe run --frozen python -B -m pytest -q tests/test_sky_bench.py tests/test_sky_rubble.py (Get-ChildItem tests/test_sky_civil_edge*.py).FullName
```

Data credits follow [DATA_SOURCES.md](../DATA_SOURCES.md). Shizuoka Prefecture VIRTUAL SHIZUOKA FY2019 LP Ground via AIGID, processed by Touge under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). 出典：静岡県 VIRTUAL SHIZUOKA（静岡県3次元点群データ）を加工して作成。 Route data © [OpenStreetMap contributors](https://www.openstreetmap.org/copyright), ODbL. The original Japanese Ministry of the Environment vegetation study remains registered.
