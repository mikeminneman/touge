# Soft edges for low roadside mats

Compare [Fine grass alone](http://127.0.0.1:8711/growth.html?ref=v9&mode=split&fineTufts=1&m=4800&yaw=-31&pitch=-7&fov=94), [Pressed colour](http://127.0.0.1:8711/growth.html?ref=v9&mode=split&fineTufts=1&feather=1&m=4800&yaw=-31&pitch=-7&fov=94) and [Feather](http://127.0.0.1:8711/growth.html?ref=v9&mode=split&fineTufts=1&feather=2&m=4800&yaw=-31&pitch=-7&fov=94) in the local preview. **Feather is the preferred trial.** It softens the dark discs beside the pavement at 4,800 m and on the uphill bank at 5,700 m. Some wide strokes of straw still look uniform at 4,850, 5,750 and 7,150 m.

## What appears to float

At 4,800 m the small round clumps are the original Skirt and Straw cards, model IDs 26 and 28. At the 1,002 × 564 resolution their projected pivots are near (668,515), (688,454) and (692,418). All 26 anchor points per plant are at least 19 mm below the visual terrain here. The top corners stand 8–73 mm above it. All three root normals differ by less than 0.5° from their supporting triangles. The edges read as detached because of a dark, nearly opaque rim over lighter earth.

The whole route has exceptions. Across the three LODs each model has 108 distinct positions including 26 distinct basal corners. The support query uses rendered terrain in local east, north, up metres at frame `a4d5ebe7fbf8424ccc68`. Heights share the original stage vertical reference. Root angles compare model up after rotation with the terrain normal directly under the pivot. The ground check is static. It cannot establish contact along a whole edge crossing a terrain fold.

| V7 model | Roots | Wind holds | Potentially treated | Root angles over 20° | Any missing corner | Missing base |
|---|---:|---:|---:|---:|---:|---:|
| Skirt | 358,481 | 1,129 | 274,149 | 1,249 | 6 | 1 |
| Straw | 51,763 | 101 | 28,487 | 140 | 1 | 0 |

All 410,243 roots with complete basal evidence have their full set of anchors below the terrain. The shallowest complete clearance is 7.23 mm rounded. The seven unresolved fits and steep normals remain flagged. The local study changes no placement, normal, geometry, motion, source mask, hold, road or collision.

## Rendering

Epic describes sharing landscape materials between objects, while Unity describes grass shading based on underlying terrain normals. These are useful precedents for reducing lighting discontinuities around roots. [Epic, Runtime Virtual Texturing Quick Start](https://dev.epicgames.com/documentation/unreal-engine/runtimevirtual-texturing-quick-start-in-unreal-engine?application_version=5.9), [Unity, Grass rendering](https://docs.unity3d.com/ja/current/ScriptReference/DetailRenderMode.Grass.html).

Here the soil tint is an original palette approximation under local illumination. There is no runtime ground-texture lookup. Pressed colour applies the tint after leaf lighting, retaining fibre contrast and more of the tall tips. Its effect is strongest for vertical scale 0.46 and below, tapering smoothly to zero at 1.01. It leaves the alpha channel unchanged. Feather adds an irregular reduction in coverage near the outside of each mat based on rest coordinates and leaf UVs. The same boundary moves with the card in both the colour and shadow programs, with no frame-dependent noise. Taking the minimum of the previous opacity and a cap means a previously empty sample cannot become opaque through this treatment.

Only V7 layer 2 may enable this option. Additional blades, wind holds, tall mats, model 27, other species and other layers are excluded. The two directional shadow samplers and four material samplers are unchanged. The shader adds one four-component varying and no textures or geometry.

## Evidence and limits

In 13 matched hardware views plus six darker repeats, all three choices preserved the same draw, triangle, plant and tuft counts at each camera. In the first 4,800 m image, median 8-bit display luma at three 7 × 7 patches was 63.6, 53.1 and 66.8 against nearby ground at 95.9, 99.0 and 88.8. With Feather, the three patches measured 74.8, 70.8 and 81.3. The ground readings were unchanged. These are projected colour samples. The captures do not measure GPU time.

The CPU check renders the same fine tufts and signed V7 stem list twice. It retains the nearest surviving card behind a faded one. At each of 272 stations, three views cover ahead, left and right, 640 × 360 each. Of 27,338,430 visible card and tuft samples, 6,441,197 initially showed eligible material. Feather changed the nearest depth in 1,773,042 samples. It exposed 825,748 ground samples and 30 previously covered road samples, with no newly covered sample and no change to any unrelated foreground card. Maximum loss of vegetation was 4,388 samples (1.90% of a frame) looking left at 4,700 m. Pressed alone has the same coverage as the original by construction.

This proxy uses a still pose, nearest level-zero atlas texels, half coverage, roots within 28 m, static depth within 36 m and no stock tree proxies or optional thickets. Repeated views count again. The result is independent of physical acreage and does not predict antialiasing, temporal behaviour or game appearance.

## Reproduce locally

Use the [fine tuft registration](SKY_TUFTS.md) first. The habitat and game packages are unnecessary. The last step needs the two private capture folders `fringe1` and `fringe2`. It checks all 57 image hashes.

```powershell
.work/tools/uv.exe run --frozen python -m integrations.sky_feather
.work/tools/uv.exe run --frozen python -m integrations.sky_feather_view
.work/tools/uv.exe run --frozen python -m integrations.sky_feather_pairs
.work/tools/uv.exe run --frozen pytest tests/test_sky_feather.py
node --test site/sky-feather.test.mjs
```

Local results under `.work/skyline/lab/feather` include `support.json` (98fd2cfc…), `review/frames.csv` (7c64aca4…) and `pairs.json` (f4d2f9d7…). A new model or placement set needs its own registered fit, coverage and capture review.
