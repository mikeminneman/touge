# Missing sky ridges in Skyline

The V9 WebGL viewer draws the regional land in one persistent packet. The regional land has openings where the surveyed corridor takes over. At long bends the same corridor returns to view well beyond its normal 1,220 m draw limit. Sky can then show through under a peak. At the 2,550 m right camera, the closest terrain at pixel (625, 221) is in tile 5_-34. Its nearest bounding-box edge is 2,251 m away and the triangle itself is 2,326 m away. The same tile explains the gap visible from 4,000 m.

## Scope and replay

The optional horizon pass draws existing terrain faces from their original signed packets in the local preview only. It reuses the source UVs, material indices, winding, positions and normals. No vegetation, physics, scenery authoring or game files change. Keep the local V9 assets and the generated index out of Git.

```powershell
.work/tools/uv.exe run --frozen python -m integrations.sky_horizon replay01
.work/tools/uv.exe run --frozen python -m integrations.sky_horizon_probe replay01
.work/tools/uv.exe run --frozen python -m pytest -q tests/test_sky_horizon.py
node --test site/sky-horizon.test.mjs
```

Choose a fresh alphanumeric label. The private output is `.work/skyline/lab/sectors/b/horizon/<label>/`. Only `lab-horizon.json` is needed by the local viewer. The approved file measures 94,080 bytes with SHA-256 `cd2db6648a5e565c3fe3d6c6387f92b12b16574e1b8caecc4bbd60abfee5a2da`. Its packet references all point into the existing V9 data. Earlier binary experiments in the same workspace are separate.

## Selection and cost

The selection grid follows the registered **guide**, in metres. It samples the road centre every 50 m, raising the eye 1.4 m. Each direction uses terrain slopes in 200 m range bins and one-degree azimuth bins. Within each original corridor tile the upper vertex per 5 m cell provides a cheap estimate. The regional vertices supply potential occluders. The screen ignores the nearest two radial bins to each candidate, allows a slope margin of 0.004 and uses the lowest estimated obstruction in three adjacent azimuths. It considers points out to 5.6 km. A two-sample neighbourhood on each side widens the selection at turns. These estimates select whole tile sections. They do not modify the terrain.

At runtime the primary renderer owns all tiles through 1,220 m. The additional renderer borrows already loaded sections through 1,260 m, then loads referenced packets with three simultaneous requests at most. It uploads only slots 1, 2, 5, 7, 12, 13 and 14 and rejects parts outside the frustum. Both sides of a split should share the horizon setting. Skip the shadow pass. Switch the study off with `far.update(null)`, which releases the extra geometry while retaining the small index.

The V9 index selected 238 of 282 corridor tiles across the route. The offline Node readback matched 1,279,345 packed vertices and 1,603,921 faces to the parent after index rebasing. A CPU estimate over 544 sector cameras found median / 90th percentile / maximum incremental raw vertex and index bytes of 5.67 / 15.01 / 19.24 MB. After frustum checks this gave 0 / 73 / 208 extra draw calls and 0 / 192,984 / 535,449 triangles. These estimates exclude temporary packets, browser and driver allocation overhead. Moving performance requires profiling, especially on lower-memory devices.

## Check the evidence

The separate ray replay uses registered right-facing 982 × 552 views at 2,550, 2,700, 4,000, 4,300, 4,550, 4,600, 7,500 and 7,600 timed metres. All nine test pixels recover the closest ground surface at their original coordinates. Eight had no near or regional face. The ninth, (773, 185) at 7,500 m, had a regional surface behind the missing corridor. The hit at (650, 121) at 4,600 m lies behind a separate slot 31 object deliberately excluded from the distant pass. The receipt keeps both hits. This check omits plant occlusion and hardware sampling. It does not prove every exposed ridge, sun direction, alternate seat or elevated camera is continuous.

Use the near stream’s **last refreshed centre** when calling `far.update(stream.origin, view.guide, stream.active[0])`. This keeps the two passes on the same side of both distance cutoffs while a moving camera travels up to 12 m between near updates.

The replay also writes `protected.json`. All 69,960 Fuji and 30,649 lake sightlines clear every additional tile’s bounding box. This finite-segment test considers all 238 tiles independent of guide and azimuth. It expands each box by 30 cm in XYZ and treats anything at least 1,200 m from the eye as potentially added, retaining 20 m of allowance around the moving near cutoff. A failed test requires closer inspection of the original faces. Existing obstructions on the original route remain possible.

## V2 diagnostic and V3 candidate

Each optional selection uses the same signed V9 parent and slots. The preview entry points are `horizon`, `horizonV2` and `horizonV3` in `site/sky-horizon.mjs`. Keep one active, including in split mode. These experiments address missing visible ground on the horizon. They do not repair holes in the underlying survey or change any stage package.

| Study | Local index | SHA-256 | Bytes | Unique tiles |
| --- | --- | --- | ---: | ---: |
| V1 | `original02/lab-horizon.json` | `cd2db6648a5e565c3fe3d6c6387f92b12b16574e1b8caecc4bbd60abfee5a2da` | 94,080 | 238 |
| V2 | `depth02/lab-horizon-v2.json` | `85a17de602d417d8ffa16cb1f7fa6cdf2e7ffad7384cba64f87f27ea0ff57337` | 319,673 | 235 |
| V3 | `guard01/lab-horizon-v3.json` | `01624c1fd46af3a6e4cf398df6fad6a9ace64ba8bb9e37e73582733fad85c50c` | 460,211 | 258 |

The three files live under `.work/skyline/lab/sectors/b/horizon/`. Only the selected JSON file is needed alongside the unchanged preview assets at runtime. The private replay requires the original registered V9 preview, the 100,609 protected rays in the local growth audit, Node, the locked Python environment and the local .NET 10 SDK at `.work/acr/dotnet/dotnet.exe`. The local CPU sampler uses framework libraries and up to two workers. It never runs the game. For a clean replay, establish the V1 input under `original02` using the first two commands in this document with that label. If the signed V1 index is already present, reuse it. Use fresh labels for new studies. Do not overwrite prior evidence.

```powershell
$env:OMP_NUM_THREADS='1'
$env:OPENBLAS_NUM_THREADS='1'
.work/tools/uv.exe run --frozen python -m integrations.sky_horizon_depth depth_replay
.work/tools/uv.exe run --frozen python -m integrations.sky_horizon_review depth_replay --holdout
.work/tools/uv.exe run --frozen python -m integrations.sky_horizon_v3 guard_replay --base depth_replay
.work/tools/uv.exe run --frozen python -m integrations.sky_horizon_moving guard_replay --base depth_replay
.work/tools/uv.exe run --frozen python -m pytest -q tests/test_sky_horizon.py tests/test_sky_horizon_depth.py
node --test site/sky-horizon.test.mjs
```

The V3 command checks the full V2 receipt, sampled camera files, additional quarter-step hits, original selection, terrain envelopes and visibility decisions by digest. A different CPU, SDK or projection change can alter a raster edge. Investigate a failed digest before approving any replacement. The moving review also checks the V3 digest. A second local V3 generation from the same V2 evidence, `guard01check`, reproduced the candidate byte for byte.

### Selection details

V2 records the nearest ground triangle at each covered pixel. It uses original corridor slots and the permanent regional surface in slot 38. A face belongs to one 8 m XY cell within its signed 128 m tile by projected centroid. It remains whole, including edges that cross cell boundaries. The CPU samples 1,360 driver views in forward, reverse and angled directions at 1,964 × 1,104, then 2,176 cardinal views of the horizon at 2,052 × 512. Two more groups of 1,360 driver views each use 982 × 552 on the original and 25 m staggered stations. Each visible cell is padded by one 50 m guide station on both sides and up to two cells in each horizontal direction inside the tile. The sampler considers the entire corridor. The 10 km bound guards the expected extent.

At runtime the existing near pass still owns the first 1,220 m. In the 40 m overlap it lends full geometry for selected tiles, so borrowed geometry always contains the entire requested subset. Beyond that range each selected group keeps its original GPU vertex data. The horizon pass changes the subset of indices only when its visibility mask changes. Offline JS readback traversed all 5,988 V2 and 10,024 V3 guide/tile references. It retained the original corner order for 25,999,796 and 55,042,820 face submissions respectively across the bands.

V2 fills the three confirmed V1 pinholes. The exact terrain hits are 2,636.74 m away in tile `9_-41` at 4,000 m right (633, 204), 2,453.62 m away in `8_-40` at (651, 198.4), and 2,110.93 m away in `6_-40` at 4,550 m right (705, 151.4). The separate light mark at 7,500 m right (739, 212) is road paint. No correction was applied there.

**Keep V2 diagnostic.** On a separate run at 12.5 m offsets, 100 of 4,068 visible camera/tile pairs had at least one nearest cell missing. V1 missed 863 pairs, but 21 of the V2 misses had been present in V1. The reported maximum samples in a missing pair counts all samples in that pair, including retained samples. V3 uses these quarter-step cameras as additional fitting data, so they cannot establish its independent accuracy.

V3 preserves every V2 selection and includes the quarter-step observations. It also restores V1 groups unless an intervening part of the permanent regional terrain blocks every straight sightline within the tested eye bounds. Each 50 m guide band has five overlapping eye boxes covering path segments and lateral offsets up to 4 m, at heights 0.55–14 m above the registered path. Each target box encloses all vertices in its group. A 4 m grid stores conservative height bounds for original regional faces. A cell is ineligible if the terrain misses its centre or the padded projection of an unmatched 3D edge intersects the cell. This includes a 3 cm height crack between apparently matching plan edges.

The CPU checks swept intervals between each pair of boxes. A potential obstruction requires one interval entirely above the terrain and another entirely below, with a vertical margin of 28 cm and continuous certified coverage in between. Unknown coverage resets the crossing test. All five boxes must independently satisfy it. Of 887,507 candidate group/band pairs outside V2, 295,563 passed this guard before adding quarter-step observations. The guard depends on the permanent surface remaining opaque, in place, and continuous over those cells. It offers no guarantee for off-path free cameras or terrain omitted by all earlier studies.

### Cost and static evidence

Mean and peak extra triangle submissions after frustum rejection are shown per camera. The paired 94° means and peaks for all three studies match the registered browser sweeps. The other figures come from CPU replay of the same slot and bounds checks.

| Camera set | V1 mean / peak | V2 mean / peak | V3 mean / peak |
| --- | ---: | ---: | ---: |
| 544 paired 94° | 53,328 / 535,449 | 26,456 / 292,079 | 47,696 / 470,487 |
| 272 forward 81° | 47,235 / 535,449 | 22,069 / 292,079 | 40,506 / 470,487 |
| 272 reverse 81° | 67,531 / 560,801 | 24,951 / 253,610 | 57,421 / 413,244 |
| 272 reverse 94° | 73,776 / 560,801 | 27,550 / 253,610 | 62,985 / 452,758 |

V3 trades some of V2’s savings for coverage. Its estimated peak extra draw calls are 232 versus 208 for V1 at the paired views. The three browser sweeps reported peak tracked bytes of 108.3 MB, 114.0 MB and 122.1 MB respectively, with peak cumulative transfer of 327.0, 377.8 and 417.5 MB. These are full viewer counters. They exclude driver overhead and cannot predict frame rate.

The following check reads only complete local sweep reports and their registered images. It verifies every file digest and rejects changes in optics, guide, plant counts, dimensions, extra query options and browser version. Source revisions that differ remain listed in the output for review.

```powershell
.work/tools/uv.exe run --frozen python -m integrations.sky_horizon_sweep horizon01 horizon02
.work/tools/uv.exe run --frozen python -m integrations.sky_horizon_sweep horizon01 horizon03
.work/tools/uv.exe run --frozen python -m integrations.sky_horizon_sweep horizon02 horizon03
```

Of the 544 candidate JPEGs, 509 were byte-identical between V1 and V2. V1 and V3 matched in 511 views. Both revisions changed 682 pixels by more than 15 in any channel compared to V1. Of these, 188 darkened by over 40 in every channel and none brightened that much. Between V2 and V3, 541 candidate images matched exactly and the remainder differed by at most two channel levels. Across all three pairs of sweeps, the unmodified V9 control images differed by at most two levels. The viewer source changed between these sweeps. JPEG differences flag places to inspect, with no inference of geometric continuity from colour alone.

### Independent V3 evidence and remaining limitations

After freezing V3, a separate CPU camera set used seed `6202601`. It includes 1,360 stratified route samples, 512 positions on the inside of 256 bends with both travel directions, and 40 moving groups of eight frames crossing 50 m band boundaries. The seven horizontal fields of view are 55°, 67°, 81°, 87°, 94°, 99° and 104°. The moving groups retain the previous near-stream centre for up to 12 m. In the actual test the longest displacement was 9.18 m. The 982 × 552 raster compares each selection against all original ground, with the regional land always present.

| Across 2,192 views and 820,709,350 ground pixels | V1 | V2 | V3 |
| --- | ---: | ---: | ---: |
| Ground pixels with no selected terrain | 2,257 | 72 | 54 |
| Pixels missing the nearest terrain face | 9,741 | 3,050 | 1,379 |
| Previously covered V1 pixels newly lost | 0 | 5 | 0 |
| Previously nearest V1 pixels newly lost | 0 | 965 | 0 |

V3 also lost zero coverage and zero nearest faces relative to V2 in this set. The 54 residual openings occur in 18 poses, including five inside bends. The largest was 13 pixels at 7,990.10 m looking back with a 67° field of view. Each moving group retained full ground coverage, with 475 nearest-face misses across the groups. The pass criterion for this study is no regression relative to either earlier selection. An empty failure list does **not** mean all physical terrain is present.

`moving-6202601/review.json` provides counts by camera group. `poses.json` and row-major little-endian signed 32-bit `pixels.bin` use the same order, with columns listed in `sky_horizon_moving.METRICS`. Additional independent runs can use `--seed` with a new positive integer. All 12 fixed ray checks and 100,609 finite protected sightlines also passed on V3. The CPU renderer excludes triangles crossing the eye plane, vegetation, other object slots, hardware depth quantization and streaming delays. Check moving views in the local preview. No in-game result follows from these measurements.
