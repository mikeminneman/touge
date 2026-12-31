# Crown light and the wooded slope below Fuji

[Fuji opening](http://127.0.0.1:8711/growth.html?m=3430&yaw=33&pitch=2&mode=split&ref=v9&woods=1&trees=1&fields=1&paving=1&leaf=1&foliage=1&tips=1&clouds=1&distance=1&water=1&flank=1&round=1&crest=1&split=62) · [Isolate only the trees](http://127.0.0.1:8711/growth.html?m=3430&yaw=33&pitch=2&mode=split&ref=v9&trees=1&woods=1&crest=1&split=70) · [Lake Ashi and the final ridge](http://127.0.0.1:8711/growth.html?m=13540&yaw=-50&pitch=-2&mode=split&ref=v9&woods=1&fields=1&paving=1&distance=1&water=1&clouds=1&shelf=1&leaf=1&foliage=1&tips=1&split=26) · [Section F shoulder survey](SECTOR_F.md)

Use the local Skyline Detailed 4.201 **V9** split. Drag across the right of the Fuji view, then move from 3,410 to 3,440 timed metres with W and S. The links combine the lighting and landscape proposals. For a single change, use Candidate, keep the camera still and switch one setting. **Cool tree crowns** selects the first grade. **Warm highlights** selects the second. **Slope below Fuji** and **Rounded canopy** switch between the two treatments of the same terrain footprint. **Lake slopes** is independent.

Keep **Warm highlights**, **Rounded canopy** and **Fuji ridge trees** together in the local preview. The figures below apply to Skyline Detailed 4.201 in the browser. No package change, drive approval or measured frame time follows from them.

## Evidence and lighting

The yellow-green near the right of the opening is much closer than the slope. `sky_foliage_trace` projects the registered terrain and the viewer's actual tree leaf cards from the parent and proposed tree layers at 12 cameras. The selected right crown falls at 15.8–17.6 m from the eye, with central maples near 50 m. The slope sample is 551–650 m from the eye and 331–390 m from the nearest guide. Confusing those distances would make a fog adjustment look attractive. It would leave the near crown largely unchanged. Full cards include transparent gaps. Trunks, wind, grass and brush are excluded from this diagnostic.

There is a more useful distinction between cover classes than between altitude bands. Restrict the local near-road evidence to ground residuals within 0.265 m and at least eight valid cells of nine. Retain the strongest upper observation per 10 m satellite pixel and use SCL 4. The table gives medians in the processed Sentinel RGB scale. The actual sampled survey elevations run from 841 to 1,046 m.

| LAS elevation (m) | At least seven high cells | RGB | Zero or one high cell | RGB |
|---|---:|---|---:|---|
| 800–900 | 1,219 | 44, 78, 39 | 197 | 82, 97, 61 |
| 900–1,000 | 5,102 | 46, 82, 42 | 877 | 84, 94, 66 |
| 1,000–1,100 | 1,205 | 44, 82, 41 | 135 | 74, 88, 55 |

The [36:44 Minami reference](https://www.youtube.com/watch?v=CvvTgq8tEio&t=2204s) by Japan Riding, Food and Sightseeing, [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/), has upper foliage at 60, 66, 24 RGB, understory at 37, 45, 18 and a distant hill at 151, 169, 197. Camera registration is approximate. The [Ashinoko Skyline 02](https://commons.wikimedia.org/wiki/File:Ashinoko_Skyline_02.jpg) panorama by Σ64, 12 September 2012, [CC BY 3.0](https://creativecommons.org/licenses/by/3.0/), separates dark green, slate and blue-grey layers. Time of year, exposure, land cover and the satellite processing differ. The palettes guide relative contrast and colour. The images remain private.

The original preview's local shadows fade over 42–60 m. The second clear-atmosphere mix starts at 245 m. The new grade uses interpolated crown height to retain a darker interior, reduces bright lime, introduces a smooth cool fill from 36 to 124 m and protects high backlit tips. It has no absolute elevation gradient. Apply only on natural leaf cards after transmission, before aerial perspective and weather. Leave bark, depth, alpha, sward and wind alone. Both GLSL exports use the same signature. No new texture or draw is required. Relative height is a proxy for internal shading. For the more general idea of per-vertex foliage occlusion see [Tiago Sousa, GPU Gems 3, chapter 16](https://developer.nvidia.com/gpugems/gpugems3/part-iii-rendering/chapter-16-vegetation-procedural-animation-and-shading-crysis).

### Matched lighting tests

`crowns1` has 32 pairs under original, overhead and low sun plus mist. `crowns2` has nine views with eight states each. The latter includes support for comparing warm against cool in daylight and low sun. Its mist frame has no separate warm-only control. The original capture selects green pixels intersecting projected cards. Both sides use exactly those pixels. This is a colour sample, with no inference that a particular tree species was identified from the survey.

| Daylight sample | Median G minus B, base / cool / warm | Luma span, base / cool / warm |
|---|---:|---:|
| Fuji right crown, 16,085 pixels | 56 / 31 / 35 | 52.4 / 35.9 / 44.5 |
| Centre maples | 35 / 27 / 25 | 56.6 / 43.0 / 48.0 |
| Bend | 45 / 21 / 21 | 46.6 / 44.8 / 48.3 |
| Shaded bank | 41 / 29 / 27 | 63.9 / 48.7 / 53.1 |
| Distant Minami | 20 / 9 / 9 | 38.9 / 27.1 / 26.8 |
| Finish | 19 / 15 / 16 | 69.0 / 59.5 / 59.6 |

Span is the difference between the 95th and 5th percentiles of display luma using weights 0.21, 0.72, 0.07. The second grade recovers some light separation in close foliage while keeping the far stand subdued. The low sun leaves a strong yellow highlight on the right. Fixed boxes over summit, sky, road, wall and water were unchanged in the controlled comparisons. Per-camera plants, submitted triangles and draw counts agreed. Those counts do not measure fragment cost.

## Refit the hillside for another road

1. Freeze the release, survey origin, drive file, target views and paired references. Here the frame is `a4d5ebe7fbf8424ccc68`, local east, north, up in metres relative to EPSG:6676 east 43,072.823889 m, north −82,134.174479 m and original LAS elevation 907.927322 m. Keep the original vertical reference. Re-register every new route.
2. Project actual visible terrain and resolve its material, depth, slope and intervening objects. On Skyline the sample uses slot 38 at timed 3,430 m, yaw +33°, pitch +2°, eye 1.4 m, lateral −1.45 m, horizontal field 81°. `sky_foliage_flank.seed` uses a selected screen region to estimate an ellipse from the first and 99th percentiles in EN, rounded to 10 m. The camera identifies a place, never a screen-space texture.
3. Generate a complete one-metre grid around it. Reject invalid satellite classes, bright or non-green pixels, points within 72 m of the guide, obstacles buffered 7 m and lake within 40 m. Check a further 1.72 m outside the material support. Shrink both axes in 10 m increments until all required cells pass. Fail a missing grid, a transposed grid or an unsupported patch. The first ellipse failed at 104 cells. The final centre (−280, −2070) m with radii (290, 210) m checked 194,452 cells. The nearest guide lower bound was 79.026 m.
4. Derive a **local** confidence gradient. The original 71-sheet mosaic has 87,535 valid cells here, of which 87,325 have repeated high returns. For this aspect use the contiguous eastern run of 10 m columns with at least 50 samples, 86% ground support and 95% repeated upper returns among supported cells. Ten columns are required. Fade finer relief in between −270 and −190 m east. The first camera box had 922/923 supported high cells. The neighbouring 864 had satellite evidence alone in this registration. Preserve that distinction in the frozen material. Recompute the side, thresholds and evidence for another slope.
5. Test terrain projection at grazing angles. At 203 crest transitions the median surface spans per horizontal and vertical pixel were 2.875 and 8.655 m. Vertical span reached 26.13 m at the 95th percentile. Conventional EN mapping elongated the brush. `sky_foliage_aspect.aim` fits a fixed world-space projector using the median sight direction and distance to the actual slope patch. The second shader uses that fixed basis with 42.3, 11.6 and 4.8 m scales at the fitted plane, adding 2.9 m directional relief only on the high-confidence side. No moving-camera coordinates are used for texture placement. Compare [Epic's world-aligned material functions](https://dev.epicgames.com/documentation/unreal-engine/texturing-material-functions-in-unreal-engine) for the underlying fixed-coordinate principle. The oblique fit and shader are original.
6. Check fresh cameras and reject changes in unrelated areas. The first treatment affected 18,273 pixels at the Fuji opening and 3,050 / 2,584 / 1,146 on the other three approach poses. Frames 7, 12, 13, 15 and 16 were bit-identical for both isolated flank pairs. In the 1,002 × 564 hardware images, the rectangle x 706–748, y 306–359 in `faces3/0-6.png` and `2-6.png` shows directional contrast dropping from 2.25 to 1.20. This ratio is the square root of the eigenvalue ratio of horizontal and vertical luminance-difference covariance. One indicates even distribution. Luma standard deviation rose from 3.98 to 5.75, mean fell from 74.90 to 71.91. Other options varied in this capture family, so only that fixed crop is compared. The independent terrain-only calculation gave 2.30 to 1.20 for overhead light and 2.32 to 1.18 for low sun.

## Resolve the actual skyline separately

A material can change the slope face. Breaking the contour requires measured height above it. Find the first terrain transitions with a depth gap over 200 m in the selected view. Resolve every hit to its owning survey sheet using `crest_sheets`. The original 71 sheets omitted this crest. Do not fill holes with the nearest survey's values.

The additional [Virtual Shizuoka survey via AIGID](https://registry.opendata.aws/virtual_shizuoka/) is a separate private input under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). 出典：静岡県 VIRTUAL SHIZUOKA（静岡県3次元点群データ）を加工して作成。 Touge cropped and processed the FY2019 LP Ground sheet from Shizuoka Prefecture on 31 December 2026. The [provider documentation](https://github.com/aigidjp/opendata_virtualshizuoka) and [project credits](../DATA_SOURCES.md) cover the survey. The original inventory, ETag, length, SHA-256, LAS bounds and point count are checked.

| Input | Registered value |
|---|---|
| Key | `2019/LP/Ground/08/MF/80/08MF8006.zip` |
| Extent | E [42400, 42800), N [−84300, −84000) m in EPSG:6676 |
| Size | 197,564,590 bytes, 10,832,104 points |
| Archive SHA-256 | `0772a33115ecd262c57681a0dec902a710b3498c6ce9e7843051b45f8074a46f` |
| Derived profile SHA-256 | `f1fd74e0b22dfbee9421129125f36b69c9b9b5490ce74417e8c1ef80ed8a744b` |

Process grid cells at their own centres. Require three class-2 ground hits and variance at most 0.36 m². Use the third highest class-1 return at least 4 m above ground with the highest below 45 m. Class 1 is unclassified, so keep dense-neighbour, scenery, civil and road exclusions. The crop is limited to this sheet and 16 m from the projected crest. The 203 transitions yielded 141 valid and 140 high observations. Within 8 m there were 5,130 high out of 5,155 usable cells in 6,674. Within 16 m, 9,713 of 9,746 were high out of 12,169. Their ground disagreement with the display at p05 / median / p95 was −5.90 / −0.13 / +8.50 m. No blanket correction is justified.

Require less than 0.70 m absolute ground residual, slope below 0.81 rise/run, over 5 m repeated headroom and over 54% high support in the local 7 × 7 m window. Apply the inner footprint, 300 m guide setback, old plants, obstacles, civil review and complete visibility checks. Vary competition by measured height, local support and a stable absolute-cell seed. Recheck the viewer's actual rounded records against the triangle under each point. Reject height above the third return, gaps and moved centres. Existing silver birch types 04, 11, 12 and 14 stand in for a woodland silhouette. Species, trunk locations, wind and season remain uncertain.

The optional 54-tree delta leaves the original registrations unchanged. No new material is needed. Each row is the existing 16-field growth JSONL contract in local east, absolute up, local south, with role `fuji-crest`. The recommended fade is 880–1,020 m. At 3,430 m its p05–95 range is 705–791 m. The original 700 m cut would hide most of it.

| Check | Result |
|---|---|
| JSONL SHA-256 | `a12df4a4fe8ef7e8841589dbdc38ec8749bbeb6864bd04f574c1e46abcb8e658` |
| Placement size | 9,542-byte private JSONL, 1,944 uncompressed viewer bytes |
| Contact | 0.017 mm maximum packing drift about the 110 mm root inset, 0.6903 m maximum survey residual |
| Clearance | 0.165 m minimum remaining crown headroom, nearest old stem 32.20 m, nearest guide 330.34 m |
| Fuji | Five-degree cone plus upper relief, 69,960 eye samples and 93 replay cameras clear |
| Lake | All 30,649 protected rays clear including 29 and 504 in two side checks |
| Projected cards | 1,296 leaf triangles plus separate stems. At 1,056 × 594 the whole-card envelope reaches 148 / 147 / 137 columns above the crest at timed 3,410 / 3,430 / 3,440 m |

Whole cards include transparent gaps and exclude trunks and foreground plant occlusion. They give an upper estimate of leaf coverage. The receipt and additive JSONL replay byte-identically.

## Rendered result and limits

The 39 private `crest1` captures compare the initial material, rounded canopy and rounded canopy with trees across the opening and 12 nearby views. All four published binary cells matched the encoded placements byte for byte. Together they transfer 1,614 compressed bytes plus the 880-byte manifest. The viewer keeps 3,888 bytes for the expanded roots and radii, excluding object overhead and any GPU buffer allocations.

At 1,002 × 564 the opening went from 378,191 submitted triangles and 105 calls to 379,811 and 107. Every camera submitted all 54 trees. The resulting 1,620 triangles include both stems and crowns. Counts are consistent across the sweep. The original and rounded materials alone used identical plant, triangle and call counts. The controlled material sample in `crest1` repeats the 2.25 to 1.20 directional ratio measured above.

| Camera | Changed RGB pixels from trees alone | Columns |
|---|---:|---:|
| Fuji preset | 767 | 145 |
| 3,290 / 3,340 / 3,375 | 5 / 289 / 0 | 4 / 73 / 0 |
| 3,400 / 3,410 / 3,420 | 346 / 302 / 541 | 79 / 71 / 113 |
| 3,430 / 3,440 / 3,450 | 523 / 410 / 60 | 115 / 90 / 16 |
| 3,460 / 3,490 / 3,520 | 27 / 0 / 944 | 12 / 0 / 164 |

Keep the preset and the nearby sweep as distinct images. Changes at the preset fell in x 613–830, y 248–309. Sky, summit, wall and lane samples stayed identical. The new silhouette breaks up the smooth line without obscuring the peak. At 3,375 and 3,490 m foreground occlusion leaves no visible contribution. The fine stems along the right crest still repeat at the preset and 3,520 m. The next silhouette trial should test fuller low branches inside the same remote crown bounds. Hold the count and measured openings. These samples test visibility. Continuous motion, frame time and the eventual 880–1,020 m fade remain unverified.

## Local replay

Use the committed lockfile and Node. The commands use the registered private data and do not launch ACR. Only explicit `--fetch` on the crest reader requests the single approved sheet. Omit it for offline revalidation of the isolated archive. Output names are exclusive. The crest and projection files remain under `.work/skyline/lab/foliage/`.

```powershell
$env:PYTHONPATH = ".;src;.work/acr/ACRMapGenerator/src"
$uv = ".work/tools/uv.exe"
& $uv run --offline --frozen --no-sync python -B -m integrations.sky_foliage
& $uv run --offline --frozen --no-sync python -B -m integrations.sky_foliage_capture
& $uv run --offline --frozen --no-sync python -B -m integrations.sky_foliage_capture --series second
& $uv run --offline --frozen --no-sync python -B -m integrations.sky_foliage_capture --series crest
& $uv run --offline --frozen --no-sync python -B -m integrations.sky_foliage_aspect
& $uv run --offline --frozen --no-sync python -B -m integrations.sky_foliage_crest
& $uv run --offline --frozen --no-sync python -B -m integrations.sky_foliage_packet --review fresh02
& $uv run --offline --frozen --no-sync python -B -m pytest -q -p no:cacheprovider tests/test_sky_foliage.py tests/test_sky_foliage_flank.py tests/test_sky_foliage_crest.py tests/test_sector_f.py tests/test_sky_distance.py tests/test_growth_ridge.py tests/test_growth_hills.py tests/test_visual_lake.py tests/test_growth_hills_preview.py
node --test --test-concurrency=1 site/dashboard.test.mjs site/width.test.mjs site/sections.test.mjs site/geotiff.test.mjs site/sky-cloud.test.mjs site/sky-distance.test.mjs site/growth-model.test.mjs site/sky-lab.test.mjs site/sky-trials.test.mjs
```

The focused run passed 114 Python tests and 74 dashboard and viewer tests. The matched checks read 64 initial, 72 comparison and 39 crest frames. The crest check also compares each decompressed viewer cell against the original records in order.

For a fresh private setup, first run `integrations.sky_foliage_trace` for the 12 depth samples and `integrations.sky_foliage_flank` for the original fit. To check the fit in place, call `sky_foliage_flank.survey()` and compare its decoded JSON to `flank.json`. The registration guards should fail on a changed release. Update the source review and camera recipe before accepting different inputs.

Contains modified Copernicus Sentinel data 2023, S2A 54SUE, 17 May. SRTM data courtesy of USGS via Mapzen. © OpenStreetMap contributors, ODbL. 出典：国土地理院 for the existing summit check. See the [distance study](SKY_DISTANCE.md) and [full acknowledgements](../DATA_SOURCES.md). Keep all raw data, derived survey grids, camera captures, bounds and placement packets private.
