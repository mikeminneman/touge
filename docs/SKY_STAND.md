# Wooded slopes across the valley

**Keep Wooded slopes at 4 km as an optional Skyline preview.** It removes most of the abrupt change from brown to blue where the road reappears on the opposite hillside. It also darkens the ground showing between sparse tree crowns. A thin warm line near the upper road and a smooth summit remain visible. The colour study keeps the landscape, road and tree geometry unchanged.

Open [4,400 m right](http://127.0.0.1:8711/growth.html?mode=after&m=4400&yaw=31&pitch=-7&fov=94&woods=1&fields=1&paving=1&horizon4=1&reliefJoin=1&roll=1&radiance=1&stand=1). Hold the camera still and toggle **Wooded slopes at 4 km**. Look between the nearest crowns, then at the long diagonal below the skyline. Compare [the wider view at 4,000 m](http://127.0.0.1:8711/growth.html?mode=after&m=4000&yaw=31&pitch=-7&fov=94&woods=1&fields=1&paving=1&horizon4=1&reliefJoin=1&roll=1&radiance=1&stand=1) and [the independent control at 7,500 m](http://127.0.0.1:8711/growth.html?mode=after&m=7500&yaw=31&pitch=-7&fov=94&woods=1&fields=1&paving=1&horizon4=1&reliefJoin=1&roll=1&radiance=1&stand=1).

## What the ground survey says

At 4,400 timed metres the bends bring several later sections of the road into the same view. The viewer draws the surveyed corridor as ground using materials 1 and 12. It draws the regional landscape as material 38. The earlier [relief treatment](SKY_RELIEF.md) reconciles two texture charts within material 38. The remaining division crosses the material boundary. The third and fourth horizon versions gave identical pixels at 4,000, 4,400 and 7,500 m.

To diagnose the 4,400 m view, trace the original display triangles through a 982 × 552 camera looking 31° right, pitch −7°, horizontal field of view 94°. Count each intersected 1 m airborne survey cell once within each region, before foreground tree occlusion. The first two rows cover x 10–339 and y 124–221, with depth gates of 330–540 m and 540–850 m. High cover means at least three returns from 4 to under 45 m above locally verified ground. The median is the upper return among those high cells.

| Projected region | Sampled cells | Valid ground | High cover | Median upper height |
|---|---:|---:|---:|---:|
| Near stand | 9,366 | 8,992 | 8,774 | 9.3 m |
| Middle stand | 5,343 | 5,094 | 4,804 | 7.7 m |
| Upper road corridor | 6,077 | 5,964 | 5,661 | 10.1 m |
| Regional slope immediately below | 7,049 | 5,495 | 5,324 | 12.4 m |
| Farther right | 11,611 | 1,406 | 1,402 | 16.7 m |

Even among warm pixels where red exceeds blue by at least 12 display levels, the near stand had high returns in 4,123 of 4,189 valid cells. Only 5,623 of the near stand's 8,774 high cells fell within a modelled tree's horizontal envelope. In the middle stand, just 923 of 4,804 fell inside an envelope with at least half its fade weight remaining. This is a geometric coverage proxy. Actual leaf transparency, view angle and foreground occlusion affect the image.

The 2004 land-cover map places 9,049 of the 9,366 near samples in rocky, windswept shrub habitat. Farther right, mapped conifer plantation and secondary broadleaf woods both occur. The [Ministry of the Environment's Hakone vegetation account](https://www.env.go.jp/park/content/000223179.pdf#page=9) describes this regional mixture. Historical polygons and upper returns cannot identify individual species. The trial keeps irregular connected masses in observed areas and leaves the poorly surveyed right side largely alone.

## Matched hardware comparison

The renderer captured 19 cameras, each with shading off and on under both the original light and low sun. Each image is 1002 × 564. Both settings use the fourth horizon pass, Fine with Join, rolling blades and the same lighting controls. Geometry, draw calls, vegetation counts and the other recorded scene counters matched within each camera. Ten cameras changed. The other nine were pixel-identical within both light pairs, including the Fuji opening, Mikuni, both Lake Ashi controls and 7,500 m.

For the upper boundary, take adjacent horizontal and vertical pairs crossing from material 1 to 38, both at 1,100–2,250 m, with depth difference under 3.5% of the nearer distance. Use the same pairs in all four frames. The hue measure is the median signed difference in red minus blue between the two materials, in 8-bit display levels. The last column gives the median largest absolute channel step in original light.

| Camera | Pairs | Hue step, original | Hue step, low sun | Largest channel step |
|---|---:|---:|---:|---:|
| 4,000 m right | 344 | 18.5 → 3 | 14 → 2 | 14 → 6 |
| 4,400 m right | 272 | 16 → 3 | 12 → 2 | 12 → 5 |
| 7,500 m right | 261 | 14 → 14 | 10 → 10 | 11 → 11 |

At 4,400 m the near region had 13,183 projected pixels at this resolution. Warm pixels fell from 5,924 to 2,629 in original light and 2,629 to 2,093 with low sun. The original-light median RGB went from (65,68,52) to (58,65,52). Some remaining warmth follows the held road corridor. Preserve the openings until closer views support any change.

## Reproduction and cost

Run `uv run --frozen python -m integrations.sky_stand` in a registered checkout with the local survey available. The generator verifies the guide, evidence and output against the original review. A rerun checks existing files without rewriting them. Run `uv run --frozen pytest -q tests/test_sky_stand.py` and `node --test site/sky-stand.test.mjs` for the focused checks.

1. Sample a 4 m lattice in local east and north, using the registered EPSG:6676 origin and project survey height. The southwest corner is (−64, −4,832) m. Row zero is south. Sample the 16 actual 1 m centres per cell, including across sheet boundaries. Require at least eight valid sites, six high and at least half of valid sites high. All four satellite colour checks must support vegetation.
2. Exclude the full 8 × 8 m bilinear footprint if it intersects a mapped hold or comes within 9 m of any guide segment. Fade out at the map edge. Measure height variation against smaller and larger neighbourhoods. Smooth only within observed cover and keep failed cells at zero. Rebuild these tests for each new landscape.
3. Store cover and cover-weighted relief in a 320 × 448 RG8 texture. The 77,379 active texels cost 110,560 bytes compressed and 286,720 bytes resident for the complete texture. Use linear filtering, clamped level zero, no row flip. Reuse the tile sampler on ground and the forest sampler on regional land. Restore the forest binding before ground draws resume.
4. After relief and before weather, blend the same sun-dependent response into each material from 255 to 2,600 m. Retain base luminance variation, reduce warm soil between crowns and fade the extra colour toward air blue with distance. One filtered lookup and two noise evaluations suffice on a supported fragment. No GPU time or native driving result has been measured.

## Longer treeline visibility

**Keep the longer fade as a separate preview alongside Wooded slopes.** [Open the paired treatment at 4,400 m](http://127.0.0.1:8711/growth.html?mode=after&m=4400&yaw=31&pitch=-7&fov=94&woods=1&fields=1&paving=1&horizon4=1&reliefJoin=1&roll=1&radiance=1&stand=1&returnTrees=1&clouds=1). Toggle **Longer treeline visibility** while watching the left ridge. A loose upper group breaks the smooth contour, with shorter stands on either side. At [4,000 m](http://127.0.0.1:8711/growth.html?mode=after&m=4000&yaw=31&pitch=-7&fov=94&woods=1&fields=1&paving=1&horizon4=1&reliefJoin=1&roll=1&radiance=1&stand=1&returnTrees=1&clouds=1) the same stand appears on the right. The trial retains 192 existing trees farther into the distance. It adds no planting sites.

### Selection and safeguards

Sample nine right-facing cameras from 4,000 through 4,400 timed metres at 50 m intervals. Use a 982 × 552 projection at yaw +31°, pitch −7°, horizontal field of view 94°, lateral −1.45 m and height 1.4 m. A trial tree must match a measured hillside position to within 1 mm horizontally and have at least 0.65 interpolated woodland support. Project candidates at 1,175–1,920 m against the surveyed terrain, the returning road out to 3,600 m and existing crowns. Use the seed and model of each original row. Count newly occupied sky pixels on opaque crown triangles, capped at three per view to favour trees seen from multiple cameras. Break ties in original packet order. This screening found 568 trees. Actual leaf transparency and wind are evaluated separately in the viewer.

Check both the 568 candidates and the 192 selected sites against the registered Fuji summit from 69,960 driver positions, upper relief and 93 replay views, plus 30,649 protected lake rays. The checks add a 0.03 m allowance to the 0.25 m margin for coordinate and envelope rounding, making 0.28 m total. All passed. These tests cover the registered sightlines only. The selected viewer pivots sit 109.888–110.152 mm below the contact surface, including 80 on regional terrain. No road, water or contact geometry changes.

Only the proposal colour pass extends the fade from 800–1,100 m to 1,700–2,140 m. A loaded source tile supplies its original rows with the new fade index. Otherwise the compact packet supplies just those same rows. Original row indices preserve the model, orientation, wind and trim decisions. At 241 eyes with two crown settings, 964 comparisons of absent or partly loaded tiles against fully loaded tiles gave identical submissions without duplicates. The shadow pass keeps its original range. This check covers submission logic, without a shadow-map readback.

### Matched views and costs

Each of 15 WebGL cameras has a disabled and enabled frame in original light and low sun, followed by an original-light reset. All 15 resets matched pixel for pixel. No changes reached image row 211 or below at 1002 × 564. The two Fuji views and the 3,900, 7,500 and 8,500 m controls matched in both lights. Nine cameras showed a clear new outline. At 4,750 m almost the whole stand is hidden.

| Right view | Changed pixels, original / low | Extra trees drawn | Extra triangles |
|---|---:|---:|---:|
| 4,000 m | 640 / 640 | 192 | 5,760 (+0.45%) |
| 4,100 m | 885 / 885 | 162 | 4,860 |
| 4,400 m | 907 / 906 | 192 | 5,760 (+0.56%) |
| 4,450 m | 1,006 / 1,005 | 189 | 5,670 |
| 4,750 m | 2 / 2 | 149 | 4,470 (+0.52%) |

At 4,400 m, 628 changed pixels fell on previously open sky across 233 image columns according to the terrain depth projection. At 4,000 m the corresponding counts were 431 and 209. Draw calls were unchanged. A separate CPU visibility sweep of both shoulders every 50 m across the stage found 77 of 544 cameras with additional submissions and 18 with only fade changes. The 90th percentile across all cameras was 1,230 added triangles, with a peak of 5,760, before occlusion. Keep the continuous fade through the weak 4,750 m angle. A camera-specific cutoff would risk a visible jump under a different heading.

The manifest costs 2,612 bytes and the compressed packet 5,026 bytes. Decoded fallback arrays use 14,592 bytes. Copies of the 13 active source arrays add up to 186,112 bytes, excluding JavaScript objects and driver allocations. No new material or sampler is required.

### Motion review

Nine 15-frame browser clips used 72 km/h at 24 samples per second, 982 × 552, 4× multisampling, yaw +31°, pitch −7° and an 81° horizontal field. The replay reproduced the added plant counts in all 135 paired frames. Across 126 transitions, 214 entries and 116 exits were consistent with the camera boundary. Every projected crown box was outside the frame on the culled side of the transition. The maximum single-step change in the longer fade for a retained tree was 0.00272 or less.

All nine warnings involved shared frame movement or changes in overall plant counts. None crossed the threshold for a jump, reversal or local spike in the isolated effect. At 4,445 m and the next frame 189 extra trees remained drawn while existing crowns moved about 20 and 17 pixels respectively in the flagged area. Five left at the next step along the right edge. The largest local excess was 6.60 display luma levels against an 8-level review threshold. The second run passed all registration and repeat checks. The saved 360 × 203 previews show continuous groups. Inspect the 2–10 pixel crowns in full-resolution motion for fine shimmer before release.

Two runs recorded paired CPU median differences of +0.7 and +0.2 ms over the 126 advancing steps. GPU differences varied in both directions within each run. The measurements include browser scheduling and cover two revisions of the viewer. They cannot establish a reliable frame-time cost or predict game performance.

### Replay and transfer to another pass

Run from the project root with the registered local terrain, hillside layers, sightline caches and viewer packets available.

```sh
uv run --frozen python -m integrations.sky_stand
uv run --frozen python -m integrations.sky_return_rank
uv run --frozen python -m integrations.sky_return
uv run --frozen python -m integrations.sky_return_publish
uv run --frozen pytest -q tests/test_sky_stand.py tests/test_sky_return.py
node --test site/sky-stand.test.mjs site/sky-return.test.mjs
```

The last generator check reconstructs the selected records independently against all 13 original files and checks any existing local outputs. Only an explicit `--write` on the publisher adds missing files in the private viewer directory. Conflicting files stop the run. The viewer loads the trial through `returnStudy(meta, offset)`, with one unused fade index after all existing ranges.

For another pass, rebuild the measured support field and choose views along both directions where a distant road corridor returns into sight. Register the local origin, vertical datum, mesh, camera path, source packets, exclusions and protected landmarks for that road. Derive a fresh ranking, then compare the smallest useful subsets at the same cameras, including occluded views. Repeat contact, streaming, sightline and moving checks before accepting the new registration. The Skyline positions, camera choices, fade ranges and selection count belong to this study.

## Credits

Contains modified Copernicus Sentinel data 2023, 17 May 2023. 出典：静岡県 VIRTUAL SHIZUOKA（静岡県3次元点群データ）を加工して作成。 FY2019 survey via AIGID, CC BY 4.0. 現存植生図2024 (環境省生物多様性センター), processed by Touge under the [centre's terms](https://www.biodic.go.jp/copyright/terms_of_service.html). Water and mapped exclusions © OpenStreetMap contributors, ODbL. Terrain via Mapzen. See [project credits](../DATA_SOURCES.md).

The distinction between individual trees and the cumulative colour of a distant stand follows the rendering approach described by [Bruneton and Neyret](https://doi.org/10.1111/j.1467-8659.2012.03016.x). The measured field and shader are original to this preview.
