# Terrace comparison at 13.065 km

**Private visual trial.** This combines the accepted [bench](SKY_BENCH.md) with a separate shoulder treatment at the first stone facing. Use the supplied cell and all 39 plant moves together, exclusively. Keep all warnings. Actual collision can be 709 mm above this shoulder and 714 mm above the earlier bench. No installation or physical approval.

## What changed

The western wall remains exactly as modelled in the [stone study](SKY_CIVIL_EDGE.md). Its first 10.35 m in plan corresponds to 13064.51–13075.02 timed metres. A short transition follows the tangent for up to another 1.73 m. This is a bound on where the fit can act. It does not assert that the whole length needs a cut. The wall, 200 mm crest recess, uphill bank, measured road, paint, post, collision and overrides are unchanged. Raising the strip immediately behind the crest by 50 mm in a preliminary clearance test would have intercepted three additional guarded rays.

The original triangulation ran diagonally between banks across the measured step. At the first wall, laser strips 90 and 91 show a 1.52–1.68 m rise in five two-metre samples. Both strips also show a step across 33 successive two-metre intervals from 13075 to 13141. The transition changes width and has numerous existing vegetation supports. No reference establishes a continuous wall type there. The wider connector stays untouched. The fan of exposed soil and the exact wall ends remain interpretations.

* Fit the western foot with road-side returns 190–410 mm from the original lower reference, within 1.5 m along the alignment. Hold out every fourth half-metre interval. The 1.2 m window used at the other wall yielded only three training points at the western start. The registered 1.5 m window gives at least four at every station.
* Crossfall is specific to this wall. Median training elevations at 0.45, 0.55, 0.65, 0.75 and 0.85 m towards the road are 86, 206, 299, 359 and 391 mm above the lower reference. Blend towards the measured turn in the shoulder. Constrain the short western transition against its 17 observed class 2 heights. These observations are fit constraints, excluded from the separate validation statistic.
* Preserve all original plan vertices and 225 outer edges. Split 366 soil parents with 2719 new shared positions. The resulting 5438 additional triangles relative to bench are in slots 1, 12 and 13. Slot 30 and every other material remain byte-identical. The closed stone core covers 510 steep child triangles. Across exposed affected faces the median, p90 and maximum angles are 54.9°, 67.6° and 74.1°. This describes the mesh only.
* Protect all three original support faces at the 13066.56 m delineator and ten parent faces sensitive to rounded edge splits. No change to deck, road or paint. Sliver differences under the edge range from −0.0691 to +0.0004 mm. The maximum calculated edit within a stationary plant envelope is 0.122 mm, including 35 mm padding. Row 9482 stays on its original support plane to 0.000012 mm after splitting.
* The nominal 700 mm cut cap produces a measured range of −700.57 to +0.66 mm over the old terrain after serialization. The upper bank and the short western return still show some peaks. The current fit preserves support and cannot remove all of them.

| First shoulder | Earlier display | Terrace |
| --- | ---: | ---: |
| Median absolute error, 18 withheld points | 263 mm | 80 mm |
| 90th percentile absolute error | 493 mm | 166 mm |
| Mean error at 17 transition constraints | 410 mm | 398 mm |
| Minimum visible height | 42 mm | 172 mm |
| Median visible height | 599 mm | 1159 mm |
| Minimum seat | 203 mm | 173 mm |
| Visible stone samples from 13065 | 8488 | 17705 |

Mesh-only views at 13050, 13061, 13065, 13068, 13070, 13073, 13078 and 13083 show no missing pavement or markers. The latter two look back. All 106249 registered sight rays retain the same 74 direct and 95 padded ground contacts for the western area. The moved mats intersect none, including the 250 mm guard. The horizontal hull of these nearby mats remains 4.74 mm outside the conservative 40 m road sight corridor. The nearest physical blade projections are 122 mm from the edge, 172 mm from deck, 374 mm from paint and 721 mm from the post.

## Paired registration

Same V9 frame, local east/north/up in metres and LAS height origin as [bench](SKY_BENCH.md). Use cell `25_-66`, group `terrace_hypothesis`, slot registration `[1,12,13,30,31,34]`. The original for the viewer remains the V9 cell. The private registration directory is `.work/skyline/lab/civil-edge/terrace/`.

| File | SHA-256 |
| --- | --- |
| index.json | `3aaa6a2c28092509dcaa3e9b5199a676cda104cf1bfcfd8fd731cdbaa03f1f61` |
| survey.json | `8fdfd477a9023e771719bbd455f6b915dcf918fea2d2183f8732c7357a563ff7` |
| roots.json | `e2171d88b2376b4e7fdeff0250073fc4ce31aac68e717360e0df6baa0d9d0b4a` |
| Cell, append .bin | `7f3b19575ca6247a42ba5587a4e94b07c4eb1845528d082b56023f85901d8d93` |
| Patched raw plant records | `8c9182ff8973851710ae2d6dca681adf773440f4e4255f5a7983c62122a87a0e` |

The cell is 954645 bytes compressed with 28-byte vertices. Slot 1 has 13790 vertices and 49335 indices. Slot 12 has 9950 and 28935. Slot 13 has 1021 and 2346. Keep the same slot 30 shader as rubble. Retain the [bench plant contract](SKY_BENCH.md) including the exact parent file, all 30 previous edits and all legacy flags. The nine new zero-based proposal rows are 9314–9320, 9322 and 9440. Leave 9321 fixed. Only move Z. The new drops range from 6.43 to 699.50 mm, median 91.53 mm. Root contact across 117 distinct chords yields 1342 endpoint and surface crossings at 8–70 mm depth across three LODs. At least 70% of the sampled tips at each level remain above ground. The separate vegetation check in `.work/skyline/lab/tufts/terrace.json` matched both pins and found no failed bases or missing tips across 15570 probes in seven variants.

## Separate check of the eastern ridges

All 7459 ground faces in slots 1 and 12 within 1.2 m of the eastern wall match the earlier bench, in order. At 7.95 and 9.90 m along that wall, two residual peaks occur about 38 mm in front of the reference line. They stand 411 and 448 mm above the fitted lower line. Both have already moved down 700 mm. In windows of ±0.39 m centred at 7.85 and 9.91 m, 39 of 50 and 32 of 46 nearby wall-side knots have already reached 699.9 mm. The two laser strips disagree near the breakline. Lower returns farther out support the existing shelf. No further cut here. A deeper trial would increase disagreement with collision.

## Reproduce

Use the matching private Detailed, V9, FY2019 ground and earlier stone, rubble and bench registrations. Run the checks read-only on the active comparison. Generation in an isolated matching workspace uses the first command without `--verify`.

```powershell
.work/tools/uv.exe run --frozen python -B -m integrations.sky_terrace --verify
.work/tools/uv.exe run --frozen python -B -m integrations.sky_terrace_ridges
.work/tools/uv.exe run --frozen python -B -m pytest -q tests/test_sky_terrace.py tests/test_sky_bench.py tests/test_sky_rubble.py (Get-ChildItem tests/test_sky_civil_edge*.py).FullName
```

Credits follow [DATA_SOURCES.md](../DATA_SOURCES.md). Shizuoka Prefecture VIRTUAL SHIZUOKA FY2019 LP Ground via AIGID, processed by Touge under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). 出典：静岡県 VIRTUAL SHIZUOKA（静岡県3次元点群データ）を加工して作成。 Route data © [OpenStreetMap contributors](https://www.openstreetmap.org/copyright), ODbL. The original Japanese Ministry of the Environment vegetation study remains registered.
