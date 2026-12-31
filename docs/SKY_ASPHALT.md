# A denser road surface for Skyline

Open the [dry comparison near Shakushi](http://127.0.0.1:8711/growth.html?ref=v9&mode=split&asphalt=1&m=5786&pitch=-9&woods=1&fields=1) and the [clearing rain study](http://127.0.0.1:8711/growth.html?ref=v9&mode=split&asphalt=1&m=5786&pitch=-9&woods=1&fields=1&weather=damp). **Asphalt grain** affects the proposed side only. For an isolated surface comparison turn off other studies and toggle the checkbox with the camera fixed. A split against V9 can include other enabled changes.

The near pavement has angular stones set into dark binder. A coarser variation in tone remains readable at driver height. The white material is muted and slightly worn across its surface. Paint remains opaque all the way to the existing edges. This preview changes no vertex, triangle, line, UV, physical material, friction, collision or game file.

## Basis for the design

The Shizuoka Prefectural Road Public Corporation specified recycled dense-graded mix (13) A for a 790 m Hakone Skyline repair in Gotemba. It described a nominal 50 mm finished course across carriageway and shoulders. The same job called for white thermoplastic and glass beads in the marking work. These are clues to material type and scale on one contract. The actual age, pigment, aggregate exposure, resurfacing boundaries and weather history across the route remain unknown. [2024 repair design, pp. 1, 7 and 19](https://siz-road.or.jp/cms/wp-content/uploads/2024/06/%E8%A8%AD%E8%A8%88%E6%9B%B8.pdf).

The display colour starts near the [civil asphalt study](CIVIL_ASPHALT.md) and [muted white finish](WHITE_FINISH.md). The original browser strip was close to RGB 241, 238, 216 before lighting. A more neutral white retains contrast against shadowed grey. No laser intensity or driving frame was treated as calibrated reflectance. No photographed pixels, stock game textures, roadside defects, tyre tracks or patches enter the new material.

Fazeel Zaffar describes distinct road materials, marking decals and rule-driven environmental masks for Playground Games. Michael McDonald discusses separate tarmac and edge finishes and avoiding visible repeats over a large world. Those production choices informed the separation of our paint, surface and shoulder. [Forza Horizon 6 roads](https://www.artstation.com/artwork/Baoa2z) and [Forza Horizon 4 rough tarmac](https://michael_mcdonald.artstation.com/projects/xzAwg4).

The fragment uses a pixel footprint to attenuate unresolved scales, following the filtering principle explained in [GPU Gems, chapter 24](https://developer.nvidia.com/gpugems/gpugems/part-iv-image-processing/chapter-24-high-quality-filtering). Wet porous pavement tends to darken and show stronger reflections. Our existing single water film already separates paint from asphalt. See [Sébastien Lagarde on wet surface response](https://seblagarde.wordpress.com/2013/03/19/water-drop-3a-physically-based-wet-surfaces/).

## Material boundaries and filtering

The registered Detailed mesh starts with the section order from the private 4.196 report. An independent reader checks the report, Detailed mesh digest, binding names and triangle counts before measuring the swatches.

| Slot | Role | Triangles | Response |
| ---: | --- | ---: | --- |
| 2 | Main asphalt | 586,734 | Dense aggregate and broad variations |
| 3 | Posts | 5,020 | Unchanged, excluded from the paint film |
| 6 | White lining and inscriptions | 238,910 | Opaque muted pigment and partial wear |
| 9 | Ochre flanks | 7,188 | Original artwork |
| 10 | Vermilion panels | 1,388 | Original artwork |
| 11 | Asphalt edge | 236,670 | Same mix, subtle variation towards the outer edge |

The forecourt, apron, gutters, kerbs and sign faces keep their existing rendering. The shader preserves any unexpectedly strong colour in the white slot. For a different road, verify material identities first. Slot numbers alone do not establish paint semantics.

At the existing edge U below 0.001 the median distance to a main-road vertex was zero. It rose to 0.244 m at U from 0.10 to 0.15 and 0.452 m at U from 0.20 to 0.24. Some edge vertices overlap or have atypical normals. U therefore contributes only a mild continuous tint. It never places markings, expands a lane or measures road width. The tint fades out when the strip becomes narrower than a pixel.

The [shader](../site/sky-asphalt.mjs) takes the longer of the two XY pixel derivatives in local metres, with a conservative slope factor. All scales use the same world coordinates across 128 m cells. The main colour fields span approximately 11 m, 1.30 m, 28 cm and 59 mm. Within a footprint of 6.7 mm the shader can resolve the nearest two irregular stone centres in a 3 × 3 neighbourhood with mean spacing 9.8 mm. A smooth boundary blends adjacent stones through a common binder. A finer 5.2 mm field is limited to footprints below 3.6 mm. These are visual sampling scales, independent of sieve mass percentages. The material tends towards a constant mean between 75 and 185 m. It adds no sampler, texture upload, shadow pass or geometry. Rendering time on a hardware device still needs separate measurement.

The local preview uses display RGB. It shades the dry material once before applying the existing sky weather layer. The film responds to view angle and wetness without a second wet tint built into the dry surface. Reflected scenery, direct sun, fog and bead retroreflection were outside the flat swatch test.

## Driver-height hardware review

Use the [aggregate option at the shaded bank](http://127.0.0.1:8711/growth.html?ref=v9&mode=split&asphalt=1&aggregate=1&m=5700&yaw=-16&pitch=-6). In matched views the strictly filtered version blurred the lane, especially on the lower half of the frame. The aggregate alternative restores a share of the existing chip signal plus fine variation gated by both projected pixel axes. The white paint and the single weather layer remain separate.

Eight matched 1,002 × 564 views in the private `aggregate1` review provided 982,525 likely road-interior samples. The check selected lower-half pixels affected by the dry aggregate switch, contracted the mask to avoid road edges, filtered bright and saturated paint and reused this exact region across all five variants. This is an inferred image region. It is less precise than a surface-ID pass.

Median across views, in 8-bit luma, the original dry road averaged 74.4, the softer study 59.4 and aggregate 64.6. Fine detail was measured as the root mean square remaining after subtracting a 1.25-pixel Gaussian blur. The same three dry views gave 2.77, 0.55 and 2.29 respectively. In showers the original and aggregate gave 1.70 and 1.65. The aggregate retained a readable near texture without the original brightness, and wet reflections remained legible. These stills do not measure shimmer in motion. Replay with the paired image command in [the grass study](SKY_TUFTS.md).

## CPU checks

The material was sampled at every face centroid of slots 2, 6 and 11 and at 65,536 deterministic local test positions. Centroid statistics give equal weight to every face. They do not estimate the area of individual materials. The following are distributed position samples before lighting.

| Long pixel axis | Asphalt mean RGB, 8-bit | Asphalt luma standard deviation | White luma standard deviation |
| ---: | --- | ---: | ---: |
| 1 mm | 68.8, 69.1, 69.8 | 11.89 | 7.61 |
| 5 mm | 67.7, 67.9, 68.7 | 5.60 | 5.36 |
| 18 mm | 67.8, 68.1, 68.9 | 5.05 | 5.11 |
| 180 mm | 67.8, 68.1, 68.9 | 3.27 | 3.76 |

At 1 mm the white mean was 194.2, 192.9, 188.0. At 18 mm and normal incidence the existing shower film took the road mean to 46.9, 47.7, 48.7. At a grazing cosine of 0.04 it rose to 82.3, 86.8, 90.9. Across the six sampled film and angle combinations the smallest pointwise white-minus-road luma difference was 46.7 encoded levels. These values describe only a controlled unlit plane.

An offline headless SwiftShader test compiled the actual directional ground program and exercised the imported fragment function. The independent NumPy calculation matched 479,232 sampled pixels within one 8-bit step per channel. Seven channels differed by that maximum. The 39 cases cover multiple pixel widths, both wet films, three incidence angles and nine excluded slots. The four example swatches use a synthetic 15 cm white stripe for a controlled side-by-side check only.

## Reproduce locally

The Python unit tests use synthetic data and Node. The full geometry check needs the original registered private report and Detailed preview. The optional CPU render uses a local Node installation with Playwright and Chromium. Set `PLAYWRIGHT_NODE` to an installed Playwright module directory and `CHROME_PATH` to a local Chromium executable if their defaults are unavailable. It blocks requests, uses a disposable headless profile and requires a SwiftShader renderer before drawing.

```powershell
.work/tools/uv.exe run --frozen python -m pytest -q tests/test_sky_asphalt.py
.work/tools/uv.exe run --frozen python -m integrations.sky_asphalt
.work/tools/uv.exe run --frozen python -m integrations.sky_asphalt_swatches
```

The last two commands write only to the local study under `.work/skyline/lab/asphalt/`. Compare `old.png`, `dry.png`, `clearing.png` and `rain.png`. The measurements are in `material.json` and `software.json`. Keep those and the raw readback private. If the procedural shape or weather code changes, repeat the swatches and check at speed for shimmer, edge seams and changes in marking visibility.
