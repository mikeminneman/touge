# The dry verge and unmown margin

The first impression at 11,150 m is a row of rounded yellow-green crowns. The actual short grasses occupy only part of that view. The local meadow experiment varies the colour of existing growth by position, height and plant type. It leaves placement, cut heights, texture opacity, geometry, motion, silhouette and shadow coverage intact.

Try Soft on [bamboo at 11,150 m](http://127.0.0.1:8711/growth.html?ref=v9&mode=after&m=11150&yaw=-31&pitch=-7&fov=94&meadowSoft=1&leaf=1&feather=2), [low growth at 8,100 m](http://127.0.0.1:8711/growth.html?ref=v9&mode=after&m=8100&yaw=-31&pitch=-7&fov=94&meadowSoft=1&leaf=1&feather=2) and [the open bank at 11,450 m](http://127.0.0.1:8711/growth.html?ref=v9&mode=after&m=11450&yaw=-31&pitch=-7&fov=94&meadowSoft=1&leaf=1&feather=2). Swap `meadowSoft=1` for `meadow=1` to see the first experiment. These are browser studies. The archived comparisons below include additional rendering options.

## Where the problem shows up

I checked the 384 eligible shoulder views in the private `drive01` sweep against their V9 registrations. The cameras look 31° left or right at 50 m intervals with pitch −7°, 94° field of view, lateral offset −1.45 m and eye height 1.4 m. Other ongoing work occupies the first 700 m, 4,000–7,000 m and 13,050–13,200 m. The study excludes those stations. A wider smooth world-space exclusion keeps the colour effect at zero across both sides of their sampled 32 m verges.

The static CPU check projects actual short plants and hedges over the existing terrain, including the original opacity atlas, pressed edges and rolled blade shapes. It assigns the closest visible plant per pixel at 640 × 360 with a 28 m root range. The terrain can occlude a plant and each plant can occlude the next. Of 384 views, 372 have at least one eligible first hit. This isolates the original registered near-field models. The offline test leaves out stock proxies, extra thickets, subsequent hedge variants, wind, antialiasing and hardware texture filtering. It can overestimate the visible area on a wooded slope.

| Timed m / camera | Dominant repeated forms | CPU first-hit pixels | FY2019 median RGB | Repeated middle-height return cells |
|---|---|---:|---|---:|
| 2,700 left | Bamboo | 57,869 | 155, 139, 84 | 455 / 552 |
| 8,100 left | All three low mats | 67,504 | 115, 105, 94 | 539 / 552 |
| 9,350 left | Bamboo | 50,608 | 149, 136, 104 | 507 / 552 |
| 10,000 left | Straw | 15,450 | 128, 116.5, 96 | 517 / 552 |
| 10,250 left | Leaf and Skirt | 40,165 | 105.5, 94, 81 | 552 / 552 |
| 11,150 left | Bamboo | 44,216 | 114, 104, 83 | 488 / 552 |
| 11,450 left | Skirt | 18,011 | 130, 120, 93 | 466 / 552 |
| 12,400 left | Skirt | 28,086 | 113, 106, 90 | 361 / 552 |

The last two columns come from separate geographic windows, 2–25 timed metres ahead and 0–12 m beyond the appropriate road edge. They use 1 m guide intervals and 0.5 m lateral intervals. The laser count requires at least three returns in the middle band. Returns also include objects other than plants. The numbers establish neighbourhood context. They cannot identify a species, prove that an individual clump exists, or set the colour in a different season. The air photos show muted, warm patches. The shader leaves shaded living leaves green.

Several large pale areas have deliberate access holds. At 2,850 m left, 552 of 552 plan samples lie in reserved space. At 7,800, 9,550, 9,750 and 10,850 m right the corresponding counts are 394/576, 411/552, 306/552 and 552/552. Photo medians at the last three are approximately (180,173,169), (179,170,167) and (172,171,173). Investigate those separately for hardstanding. Do not fill them with new plants. At 11,250 m left, 275 of 576 plan samples carry later sightline holds even after the earlier tests. All existing protections remain active.

## Colour model

Eric Wohllaib describes procedural appearance and movement per grass blade at Sucker Punch. [GDC presentation](https://www.gdcvault.com/play/1027033/Advanced-Graphics-Summit-Procedural-Grass). Jaap van Muijden describes artist-controlled placement rules for layers of a landscape at Guerrilla. [Guerrilla presentation](https://www.guerrilla-games.com/read/gpu-based-procedural-placement-in-horizon-zero-dawn). Touge uses its own measured placements and an original shader. No third-party game art, shader code or meshes enter the study.

Three oblique bands of about 29, 8.8 and 3.2 m modulate a shared tendency towards dry or fresh growth. The root seed and local resting stem add smaller variations. The common field stays fixed in local east and north metres across packet boundaries, wind phases and LOD changes. The shared component has a nearest-neighbour correlation of 0.971 for the 449,601 qualifying mat pairs and 0.918 for 25,237 hedge pairs. Each root contributes at most one directed pair between 1 mm and 1.5 m apart. This measures colour coherence around the proposed placements, independent of geometry, lighting and the survey.

The material runs after leaf transmission and the existing fringe treatment and before atmospheric perspective. There is one additional four-component varying, no new sampler and no geometry pass. Disabled, protected, stock and tree records return the existing colour. Bright neutral flowers are protected. The original option warms short stems and cools bright hedge crowns. Soft retains the hedge treatment and reduces warming towards the rims of flattened mats. Some tips remain greener within each dry patch. Neither option changes the way a gap is counted.

## Matched tests

The first two hardware sets `meadow1` and `meadow1r` compare the same pose with and without this treatment under both the original and low sun. Pixel summaries for named model groups use only the interior of the static CPU masks after a one-pixel erosion, resampled to the captured frame. The masks are an approximate registration, especially where leaves move. They do not establish a pixel-perfect match between the CPU and hardware views.

At 11,150 m left the interior bamboo luma drops 10.8 levels in the original light and 9.1 in the low sun, on an 8-bit display scale. At 11,450 m left the first experiment shifts the mean red minus green of interior mat pixels from +1.6 to +13.4 under the original light, and from +3.1 to +15.0 under low sun. Some pressed mats look orange against the ground. That prompted the Soft comparison.

I recommend **Soft**. In `meadow2` and `meadow2r`, images 0, 1 and 2 show off, first experiment and Soft in daylight. Images 3, 4 and 5 repeat the order under low sun. The 26 poses retain matching plant, tuft, triangle and draw counts across all six states. At the 22 shared poses all 88 repeated control and first experiment frames match the first run pixel for pixel. These are stills, with no timing or drive claim.

| Interior mat samples | Light | R−G off | First | Soft | Luma change, first / Soft |
|---|---|---:|---:|---:|---:|
| 8,100 left | Day | −7.4 | −2.2 | −5.4 | +4.9 / +2.0 |
| 8,100 left | Low | −5.7 | −0.9 | −4.0 | +4.3 / +1.7 |
| 10,000 left | Day | −1.8 | +1.6 | −0.3 | +3.2 / +1.6 |
| 11,450 left | Day | +1.6 | +13.4 | +4.0 | +9.6 / +1.7 |
| 11,450 left | Low | +3.1 | +15.0 | +5.4 | +9.0 / +1.6 |
| 11,800 right | Day | −3.6 | −1.9 | −3.6 | +0.2 / −0.6 |

Soft retains the darker crown response at 11,150 m and takes the orange cast off the open bank. The silhouettes still repeat at 2,700, 9,350 and 11,150 m left, where the census finds many bamboo pixels. Check any alternate crown shape against the original protection volumes before trialling it there. Another visible pattern is the sharp green base of the little Cover clusters above the pressed mats at 8,100 and 10,000 m left. Check these for ground contact before changing the mat colour again.

Both light settings give zero changes at the start and at the 4,200 m right and 4,800 m left controls. At 13,150 m the camera sees distant vegetation beyond the reserve. The first experiment changes 2,172 daylight pixels in rows 211–232 of the 564-row image. Soft changes 2,171 in rows 211–229 under daylight and 2,215 in rows 211–230 under low sun. No foreground difference was observed.

The shared renderer calls either `meadowRoot` or `meadowRootSoft` from `meadowVertex` before wind displacement, with identical geometry inputs. In both cases `meadowFragment` supplies `meadowColour` after the existing fringe treatment. Both exports live in `site/sky-meadow.mjs`. The two choices share one interpolation slot. The V9 comparison shader stays separate.

## Reproduce

Prepare the registered [Roll](SKY_ROLL.md) proof, local `drive01` image pairs, [coverage audit](GROWTH_AUDIT.md) and the fourteen original FY2019 orthophotos first. The static replay uses one .NET worker. Python checks all 768 eligible image hashes, the civil and survey caches, individual 20 cm reference sheets, the shader and the census.

```powershell
.work/tools/uv.exe run --frozen python -m integrations.sky_meadow_view
.work/tools/uv.exe run --frozen python -m integrations.sky_meadow
.work/tools/uv.exe run --frozen python -m integrations.sky_meadow --paired
.work/tools/uv.exe run --frozen python -m integrations.sky_meadow --soft
.work/tools/uv.exe run --frozen pytest tests/test_sky_meadow.py
node --test site/sky-meadow.test.mjs
```

The optional paired command needs the first local hardware sets. The Soft command includes both sets and yielded report SHA-256 `9cda8d9026b250bebda4e5433baf77be4084e6c20e42f78b3a17931d02560134`. Results remain in `.work/skyline/lab/meadow/report.json` and `probe/meadow.csv`. Orthophoto samples use EPSG:6676 metres registered by their world files. No image data is added to the public repository.

出典：静岡県 VIRTUAL SHIZUOKA（静岡県3次元点群データ）を加工して作成。 [Shizuoka Prefecture via AIGID](https://registry.opendata.aws/virtual_shizuoka/), [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Guide and mapped features © [OpenStreetMap contributors](https://www.openstreetmap.org/copyright), [ODbL](https://opendatacommons.org/licenses/odbl/1-0/).
