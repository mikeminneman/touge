# Hakone · Roadside vegetation and the dark valley

**Keep the mixed planting and restrained valley lift as the WebGL candidate.** [Drag the split through the uphill scrub](http://127.0.0.1:8711/verge.html?set=v2&v=mixed&m=391&valley=soft&wipe=0.20), [check the first bend](http://127.0.0.1:8711/verge.html?set=v2&v=mixed&m=42) or [ride the reserved stretch](http://127.0.0.1:8711/verge.html?set=v2&v=mixed&m=500&valley=soft). Hold for before restores the old tree shapes and bare verge. The split changes vegetation alone. Both halves use the same valley map. To compare with [the unmodified Lean view](http://127.0.0.1:8711/verge.html?set=v2&v=bare&m=391), choose Original Lean and Before.

The reference is [material review 01](VISUAL.md), stage UCAS prefix `56faa46961ea437c`, frozen Pilot 04 meshes. The two demos share those files. The tested survey frame is `503acefc314e32cd25f1`. All new plants are procedural proposals in a local viewer. The station buttons are review points along the forward timed midpoint. Survey notes follow the forward stripe. No planting in the game package, no road or collision changes, no new installation.

## Where the dark band comes from · 4.VQ.007

[Look 30° right at 411 m](http://127.0.0.1:8711/verge.html?set=v2&m=411&yaw=30&v=bare&view=raw). Toggle the valley treatment in Texture only, then choose Light only. The slope is dark even before shading. The preview blends a relatively bright synthetic survey margin into darker imagery over 60 m. Lean deepened the green midtones further. The distant dark crest is a real occluding surface in the mesh. Raising the whole valley or adding fog would flatten it.

- At 1280 × 720 the nearest-hit check found no empty pixel centres below the skyline at 0° or 30° right. At +30° median unlit Lean luma goes from 111 near contact (0–15 m) to 62 at 45–60 m beyond the rim. The median directional multiplier goes from 1.076 to 1.039. The tiny blue strip hits the water mesh at 133 pixel centres, at most five pixels tall. Conservative tree cylinders missed those rays. This sampled test cannot exclude subpixel cracks. It does not establish water visibility in the [Drive 04 game view](http://127.0.0.1:8711/stage.html?view=match&shot=12).
- On 44,968 visible vista samples 65–180 m from the rim, median unlit encoded Y′ is 73.59 for Pilot 04, 64.52 for Lean, 74.66 with the lift. Estimated lit Y′ is 79.89, 70.98 and 81.03 respectively. At zero yaw the corresponding lit medians are 75.26, 66.43 and 76.73. These are bilinear top-mip estimates before tree opacity or multisample filtering. The diagnostic uses 689 rim vertices. The live shader samples the actual mip chain.
- [The trial](../integrations/valley_trial.py) restores shaded value near the rim before the standard blend and lake mask. It never uses a driver's position. The first attempt restored 46% of lost chroma and drew a conspicuous green shelf. The retained 17% treatment rises at 30–65 m, tapers at 180–375 m. Exactly 64,962 decoded texels change, 19.57–372.67 m from the rim after BC1. Contact and the distant ridge survive. ACR shadows, culling and the game-side rim allowance still need 4.29.

## Why these plants · 4.VQ.008

I reviewed [G10★ドライバー, 4:45–54](https://www.youtube.com/watch?v=t8QqWWLHZyM&t=285s) and [saso0000, 3:53–4:00](https://www.youtube.com/watch?v=ixwybNtUDGM&t=233s) downhill on Hakone Skyline. The leafy drive has irregular shrubs beside pale supports, open views to the twin summit and thicker foliage above the uphill cut. The dry drive shows straw tips, dark scrub and isolated crowns on exposed slopes. The contrast between pale grass, shaded leaves and open ground matters more at speed than individual leaf shapes. Season, mowing, lens and exposure differ or are unknown. Visual observations only in the official player. No media retained.

The FY2019 survey probe sampled 0.5 m discs at 1 m intervals, 1.5, 2.5 and 3.5 m beyond the right pavement edge. Of 1,221 timed rail-side discs, 867 had local ground support. 157 had at least three unclassified returns 0.2–1.2 m above the fitted ground and fewer than three above the band. Median within-disc median was 0.56 m. Another 571 had three or more higher echoes. Wires, overhanging canopy and overlapping discs preclude a plant inventory. The coarse 2004 vegetation map supports low bamboo and exposed scrub as a palette. It cannot identify current species or individual positions.

[Placement](../integrations/verge_sites.py) reconstructs the prepared right cable lines, uses the left pavement edge for the uphill side and keeps feature IDs, provisional methods and zone attribution. Inputs must share the survey hashes, path and origin. Work is local east, north, up in metres from EPSG:6676 and the original survey Z. The generator accepts 9,681 of 19,311 seeded proposals. Of 4,771 right placements, 2,540 depend on weaker continuation evidence. Treat those as particularly provisional.

- Height comes from the rendered triangle under the root. Four more samples check slope and relief. Missing support, rise/run ≥1.25 or a sampled height change above 84% of plant height rejects the site. This samples the footprint and does not certify every blade.
- Horizontal footprints clear pavement by ≥0.4502 m and cable lines by ≥0.1025 m. Larger scrub clears lines by ≥2.22 m. Walls, coping, curbs and markers have a 0.35 m buffer. All seven timed openings have an additional 0.8 m station setback. Buried wire samples have ≥5.04 m clearance. Soft contact shade can extend past a plant. The 361.88 m fault remains visible from [350 m](http://127.0.0.1:8711/verge.html?set=v2&m=350). The main worker retains 4.28.
- A deterministic atlas of original blade fans, narrow leaves, scrub and rounded crown sprays feeds four instanced draws. Fixed crossed planes have 3, 5, 7 and 5 cards per cluster. Mipmaps, multisample coverage and distance fades limit shimmer. Grass, sprays and shrubs fade out by 110, 174 and 258 m. Revised crowns stay on the existing 235 tree anchors and replace their leaf mesh. The trunks and proxy shade remain. An earlier alpha mask caused white leaves against the sky. Coverage now writes sky alpha, and crown tiles omit the dangling stem bundles.

**Reserved review.** At 500 m the wires still guide the right turn. Grass alone leaves the upper bank sparse. At 554 m the visible road edge survives the change in slope. [607 m](http://127.0.0.1:8711/verge.html?set=v2&m=607&valley=soft) is the weakest stretch. The kink in the wires remains obvious and the right verge is thin. Only 1 of 48 probes had local ground support from 600–625 m, versus 71 of 75 from 625–650 m. Growth returns by [639 m](http://127.0.0.1:8711/verge.html?set=v2&m=639&valley=soft). No large pop or loss of bend cues in sampled moving views. Fine edge shimmer and flat leaf planes in a close side view remain possible. Keep oversize white markers separate on 4.30.

## Cost and reproduction · 4.VQ.009

28 December 2026, WebGL 2 in the in-app browser, Core i7-10875H, 31.9 GiB RAM, RTX 3080 Laptop installed. The active adapter and actual VRAM use were unavailable. Multisample coverage, 4× ground filtering, original markers, unchanged light, 1.32 m camera, 80° horizontal FOV, −3° pitch, zero yaw. Camera review at 14 m/s. The timing loop separately renders 1280 × 720, warms up for 30 frames, then advances 2 m per animation callback from 0 through 650 m. Three rotated runs per treatment, 978 intervals per row. The worst location is the submitted station for the interval. These timings are refresh-limited. They cannot establish spare GPU capacity or game performance.

| Treatment | First view ms¹ | Calls | Triangles submitted | Added buffers² | p50 / p95 ms | Pass p95 ms | Worst ms and station |
| --- | --- | ---: | ---: | ---: | --- | --- | --- |
| Before · Lean | 457 (396–499) | 13 | 1,351,432 | — | 16.7 / 16.9 | 16.8, 17.1, 16.8 | 18.6 at 258 m |
| Grass | 464 (392–502) | 14 | 1,393,768 | 5.55 MiB | 16.7 / 16.8 | 16.8, 16.8, 16.8 | 19.0 at 74 m |
| Mixed | 511 (441–520) | 16 | 1,391,756 | 5.79 MiB | 16.7 / 17.0 | 16.8, 17.3, 16.8 | 18.3 at 532 m |
| Mixed + lift | 498 (433–617) | 16 | 1,391,756 | 5.79 MiB | 16.7 / 17.0 | 16.8, 17.3, 16.8 | 17.8 at 102 m |

¹ Median and range on three repeat page visits at 391 m, navigation through two animation callbacks. Setup took 40–89 ms in those visits. Cold storage was not isolated. The browser always initializes all vegetation for comparison. No interval above 50 ms in 3,912 frames. A prior full-map run had p95 17.1, 17.1, 17.1 and 17.2 ms with no hitches. Retain the mixed treatment within the provisional +2 ms p95, 8 MiB plant buffer and 1 MiB preview growth limits.

² Per-treatment allocation estimates, excluding driver overhead. One RGBA8 1024 × 512 original atlas and one RG8 1024² contact mask with mips, plus 32 bytes per instance. Mixed draws 7,056 grass, 2,053 narrow sprays, 572 scrub and 5,405 crown clusters. The full comparison keeps the original mesh available too. A split adds one original leaf draw. Submitted triangles include clipped and faded geometry. Visible pixel and triangle counts were not measured.

Lean's existing browser assets are 38.86 MiB. [Version 1](http://127.0.0.1:8711/verge.html?set=v1&m=391&valley=soft) loaded another 1,051,464-byte PNG and a second mipmapped RGBA texture. [Version 2](http://127.0.0.1:8711/verge.html?set=v2&m=391&valley=soft) uses the same pixels. It sends 641,505 bytes for the site manifest and on demand 132,155 bytes for both states of a 316 × 297 rectangle. Both states decode to 750,816 bytes in CPU memory. Updating one original texture and regenerating mips saves about 5.33 MiB of texture storage. Combined extra data is 0.74 MiB excluding code and transport overhead. The manifest and patch hashes begin `bdbcb2618bffa1c1` and `9a3b624e69315358`. The two offline 1024² BC1 maps each occupy 699,192 bytes including header and 11 levels.

The existing Lean package is 427.80 MiB. Neither planting treatment has been exported into ACR. No separate packaged download, asset batching, frame time or memory claim is available for those treatments. On this 860 m survey the site manifest averages about 0.71 MiB/km. Do not multiply the fixed textures by distance. Longer routes need spatial batches with local contact masks and checks for uninterrupted transitions. Recheck which side has cables, source classes, seeded anchors, total canopy budget and the independent holdout before reuse. This adapter expects an undivided forward section with right cables and a left bank. Mismatched frames and unsupported rails fail closed.

### Replay on the dashboard checkout

Use the cached survey snapshot, [versioned material set](VISUAL.md#reproduce-and-resume), local satellite crops and pinned ACRMapGenerator BC1 encoder. Choose fresh output names each time.

```powershell
$uv = ".work/tools/uv.exe"
$base = ".work/reviews/visual-01"
$v = ".work/reviews/visual-02"
& $uv run --frozen python integrations/valley_trial.py "$base/lean.json" --preview site/generated/visual/v1 --out "$v/next"
& $uv run --frozen python integrations/verge_demo.py site/generated/visual/v1 $base --seed 7325 --valley "$v/next" --out site/generated/verge/v3
& $uv run --frozen touge notes --project hakone --check "$v/sections-draft.json"
& $uv run --frozen pytest -q
node --test site/dashboard.test.mjs site/width.test.mjs site/sections.test.mjs site/visual.test.mjs site/verge.test.mjs
```

Open [the replay](http://127.0.0.1:8711/verge.html?set=v3&m=391&valley=soft). The exporter verifies the frozen index, asset digests, decoded control and exact round trip. Omit `--valley` for plants alone. Select Before and Original Lean for rollback. Keep raw data, measurements and drafts private. The recorded scope covers generated placement and appearance only.

**Next coordinated test, 4.VQ.005 and 4.28–30.** Follow [the controlled drive checklist](VISUAL.md#next-coordinated-drive--4vq005). First compare the existing original and Lean packages. Check the dark band at 391–411 m and the distant silhouette near the runoff. Confirm an alpha-tested, instanced material path with engineering before attempting a planted build. Compare wire visibility, bend readability, frame pacing and actual package growth at the same settings. Keep the terminal, weak continuation evidence and runoff kink separate from art approval.

Contains modified Copernicus Sentinel data 2023. Survey © 静岡県 VIRTUAL SHIZUOKA FY2019 via AIGID (CC BY 4.0), USGS SRTM via Mapzen, lake © OpenStreetMap contributors (ODbL). Derived vegetation zones from 現存植生図2024 (環境省生物多様性センター), accessed 28 December 2026, [PDL 1.0](https://www.biodic.go.jp/copyright/terms_of_service.html). See [input credits](../DATA_SOURCES.md).
