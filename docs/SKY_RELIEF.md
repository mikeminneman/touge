# Skyline hillside shading

**Keep Softer slopes with Blend across hillside seams for the preview.** The blend removes the hard purple diagonal under the trees, most clearly at [7,500 m right](http://127.0.0.1:8711/growth.html?mode=after&m=7500&yaw=31&pitch=-7&fov=94&fields=1&woods=1&paving=1&reliefJoin=1) and [4,150 m right](http://127.0.0.1:8711/growth.html?mode=after&m=4150&yaw=31&pitch=-7&fov=94&fields=1&woods=1&paving=1&reliefJoin=1). Switch **Blend across hillside seams** off and on with the camera held still. Keep **Extend forest shading** optional. Try that switch at [8,650 m left](http://127.0.0.1:8711/growth.html?mode=after&m=8650&yaw=-31&pitch=-7&fov=94&fields=1&woods=1&paving=1&reliefEdge=1). It softens part of the grey bank but leaves a strip where evidence runs out.

These local cameras show the treatment on the current viewer. The measurements below use matched captures with the rest of the scene fixed. This work changes colour and texture in WebGL only. It leaves roads, tree placement, silhouettes, water, collision and the installed stage alone.

## Finding the cause

The first clue came from [the left view at 13,150 m](http://127.0.0.1:8711/growth.html?mode=split&ref=v9&m=13150&yaw=-31&pitch=-7&fov=94&woods=1&fields=1&paving=1&split=76&reliefFine=1). A band 595–738 m away drew on just 44 nearest texture samples. **Fine** (Softer slopes) uses continuous 3D noise anchored to the terrain. Its four scales of 46, 9.8, 4.15 and 2.05 m fade with distance. In the window from (744,191) to (817,207), median RGB moved from (74,79,88) to (84,93,85). Local luma detail rose from 1.20 to 3.36 levels, measured as the standard deviation after removing a 1.5 px Gaussian mean. Fine also reduced streaking in the first attempt. At 7,500 m right, the 95th percentile absolute luma change against untreated terrain fell from 24.43 to 14.90 levels.

Two different causes remained under the tree line.

* **7,500 m right.** At x 791, y 281–293 the hillside lies 713–746 m away. The detailed and regional parts of the texture atlas meet near y 297. The first treatment skipped the detailed part, even with strong survey support on both sides. **Join** (Blend across hillside seams) uses the same world-space evidence across this boundary. Only the eligibility test changes. The original texture coordinates and lighting remain intact.
* **8,650 m left.** At x 346, y 225–265 the whole strip uses the regional texture. The slope lies 420–517 m away but just 131–137 m from a different part of the winding road. Setback rules and airborne survey gaps weaken the treatment. All 110 observed samples in 21 weakly supported cells show high returns. The missing areas remain uncertain. **Edge** (Extend forest shading) increases support where the evidence and clearance tests below allow it. The upper brown patches and abrupt end of some tree groups still need separate review.

## Matched viewer results

There are 17 triplets at 1002 × 564 px. L and R use yaw −31° and +31°, pitch −7° and horizontal field of view 94°. The three named cameras use the viewer's 81° presets. Eye height is 1.4 m and lateral offset is −1.45 m. All distances are timed metres.

The first two counts compare consecutive settings. **Both** compares Fine with both options enabled. A pixel counts once if any RGB channel changes. Strong changes and P95 refer to the Both comparison. Strong means an absolute change of at least five levels in display luma Y = 0.21R + 0.72G + 0.07B. P95 is the 95th percentile of |ΔY| among changed pixels. The two incremental counts can overlap.

| Camera | Join vs Fine | Edge added to Join | Both vs Fine | Strong | P95 |
|---|---:|---:|---:|---:|---:|
| 3,430 m · Fuji | 184 | 0 | 184 | 0 | 0.93 |
| 4,000 m · Right | 1,494 | 4,467 | 5,250 | 715 | 8.46 |
| 4,100 m · Right | 13,806 | 11,825 | 20,592 | 7,762 | 16.48 |
| 4,150 m · Right | 16,363 | 11,971 | 22,462 | 9,070 | 16.48 |
| 4,250 m · Right | 6,132 | 8,945 | 10,776 | 2,927 | 13.41 |
| 4,400 m · Right | 4,583 | 4,127 | 6,931 | 2,367 | 14.94 |
| 4,750 m · Left | 178 | 202 | 206 | 11 | 4.99 |
| 7,500 m · Right | 5,245 | 7,749 | 10,192 | 2,274 | 11.62 |
| 7,550 m · Right | 6,269 | 5,800 | 8,348 | 2,582 | 12.62 |
| 8,450 m · Left | 0 | 3,454 | 3,454 | 107 | 4.30 |
| 8,650 m · Left | 0 | 7,834 | 7,834 | 436 | 5.13 |
| 10,450 m · Right | 0 | 3,419 | 3,419 | 0 | 2.44 |
| 11,450 m · Left | 0 | 0 | 0 | 0 | – |
| 11,940 m · Lake Ashi | 0 | 0 | 0 | 0 | – |
| 13,150 m · Left | 0 | 0 | 0 | 0 | – |
| 13,500 m · Left | 0 | 0 | 0 | 0 | – |
| 13,540 m · Final ridge | 0 | 0 | 0 | 0 | – |
| **Total** | **54,254** | **69,793** | **99,648** | **28,251** | |

All recorded scene counters, including draw calls, triangle and plant counts, matched within each triplet. The Fuji summit, both lake openings and the 13,150 m road sample were pixel-identical. The rectangles, excluding their right and bottom edges, were (355,142)–(713,274), (291,319)–(404,333), (5,245)–(173,274) and (482,385)–(778,469), respectively. The small change in the Fuji frame lies at lower right, away from the summit.

### Measuring the seam directly

The display mesh has 918 paired chart edges and 36 exposed edges. Sample both sides at 33 identical positions per paired edge with identical normals, lighting and distance. The 30,294 samples per eye give zero blend-weight mismatch with Join. At 7,500 m the peak absolute channel mismatch falls from 21.60 to 3.10 levels, equal to the underlying atlas mismatch. This test includes hidden faces.

In the rendered images, project horizontal and vertical pixel neighbours across the charts. Require both distances between 465 and 2,020 m, depth difference within 3.5% of the nearer point and base support above 0.35 on both sides when joined. Five full-resolution probes yielded 290, 241, 187, 168 and zero pairs at 4,100 R, 4,150 R, 7,500 R, 7,550 R and 8,650 L. This selects from terrain alone before inspecting image differences. Vegetation, railings and antialiasing can affect the final pixels.

| Across 886 pairs | Fine | With Join | With Join and Edge |
|---|---:|---:|---:|
| Largest RGB channel step, median | 6 | 4 | 4 |
| Largest RGB channel step, P95 | 14 | 11 | 11 |
| Pairs with a step of at least 8 levels | 292 | 114 | 120 |

The main gain comes from Join. Edge affects a broader area but adds only 3,251 strong changes over Join. Its best use is on slopes like 8,650 m where the atlas fix has no effect.

## Repeating the process on another road

1. **Register before shading.** Use a projected metric grid. Declare east, north and up, the local origin and the survey height reference. Skyline uses EPSG:6676 horizontally and local elevation relative to the stage survey origin. Bind the mesh, guide, vegetation evidence, shoreline, prior artwork and manual holds to that frame. Reject unknown atlas regions, mixed-chart faces or mismatched positions and normals. Reconstruct the paired perimeter on each new map.
2. **Rank views along the entire guide.** Compare both shoulders every 50 timed metres under two lighting setups. On the 13,596.883 m Skyline stage this gave 544 views. A colour screen flagged 233. At 327 × 184, require a connected region of at least 44 matching samples spanning at least 13 × 3 pixels with Fine weight above 0.15. This retained 131 views. In 128 views showing the detailed chart, 1,201 of 2,871 depth-consistent cross-chart neighbours had a weight jump above 0.20 with Fine, 10 with Join and 23 with both. These are projections before plant occlusion. Confirm priorities at full resolution.
3. **Rebuild the evidence.** At each 20 m cell check all four 10 m satellite observations for vegetation classification and green colour. Sample 25 airborne survey sites at 4 m spacing. Count repeated returns 4–45 m above observed ground as upper cover. Keep the species uncertain. Exclude water, known structures, protected views, prior treatments and unsupported land. Use the new road's survey coverage, season and clearance policy.
4. **Test the whole filter footprint.** Edge checks each contributing 40 × 40 m square against all guide segments, including switchbacks. The Skyline minimum was 110.065 m with a 110.05 m threshold. Of 3,066 strengthened cells, 3,003 have at least eight observed sites and at least 56% upper cover. Another 63 have fewer than six sites, darker vegetation colour and a footprint at least 5 m inside historically mapped woodland. Cap this fallback at 49% before fading. Keep this source of uncertainty visible in review.
5. **Check tile boundaries.** Keep four cells of overlap for the distance transform and discard them when writing tile interiors. Reassembling 64 tiles of 96 × 96 cells reproduced the whole Skyline map and compressed data exactly. The base treatment also matched whole-window bakes on six guide tests covering Hakone, Hakone Pass, Minami, Shakushi, Nagao and Ashinoko. Those guides share regional evidence. A new region still needs fresh registration and visual review.

For a registered local survey use the locked project environment and the `integrations.sky_relief` modules. Run the sweep and trace on fresh inputs, then compare the original and Fine reviews. Use the edge audit, page and view checks before requesting a matched renderer pass. Existing receipts protect earlier results. Keep captures and generated data local.

```powershell
uv run --frozen python -m integrations.sky_relief_review --fine
uv run --frozen python -m integrations.sky_relief_transfer
uv run --frozen python -m integrations.sky_relief_edge_audit
uv run --frozen python -m integrations.sky_relief_edge_page
uv run --frozen python -m integrations.sky_relief_edge_views
```

Use `integrations.sky_relief_pairs` with the capture directory and `--pair 0 1`, `--pair 1 2` and `--pair 0 2` in a fresh review. Negative tests cover atlas drift, broken paired geometry, depth discontinuities, held areas, sparse evidence and interpolation reaching the road. The focused run passed 140 Python and 66 JavaScript tests.

## Rendering budget

One 768 × 768 RG8 map uses 1,179,648 bytes of texture data. The compressed base is 287,536 bytes. Edge is 287,652 bytes, 116 more as a replacement. Loading both for comparison costs a second full texture. Join uses the same map and allows the existing shading work to run over more fragments.

Store support in red and support times open-cover tone in green, with the first row at the south. Use linear filtering, clamp to edge and level zero. Reuse unit 10 for landscape slot 38 only, after lake slope shading and before weather. Fine samples the map once within its bounds from 255 to 4,150 m. It uses up to eight 2D noise evaluations below 995 m, six to 1,810 m and four beyond. No GPU frame-time, driving stability or native appearance claim follows from the image and draw counts.

## Sources

Contains modified Copernicus Sentinel data 2023. Sentinel-2 L2A, 17 May 2023. 出典：静岡県 VIRTUAL SHIZUOKA（静岡県3次元点群データ）を加工して作成。 Shizuoka Prefecture FY2019 airborne survey via AIGID, CC BY 4.0. 現存植生図2024 (環境省生物多様性センター), processed by Touge under the [centre’s terms](https://www.biodic.go.jp/copyright/terms_of_service.html). The vegetation classes used around the two focal slopes date to 2004. Terrain via Mapzen. Guide and water © OpenStreetMap contributors, ODbL. See [project data credits](../DATA_SOURCES.md).

The original shader separates the coarse surface from finer procedural detail. Technical background comes from [Asirvatham and Hoppe on multiscale terrain](https://developer.nvidia.com/gpugems/gpugems2/part-i-geometric-complexity/chapter-2-terrain-rendering-using-gpu-based-geometry), [Epic on detail textures](https://dev.epicgames.com/documentation/unreal-engine/adding-detail-textures-to-unreal-engine-materials) and [Guerrilla on procedural placement](https://www.guerrilla-games.com/read/gpu-based-procedural-placement-in-horizon-zero-dawn).
