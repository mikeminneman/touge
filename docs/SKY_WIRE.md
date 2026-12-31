# Guardrail cable visibility in motion

The local Skyline viewer has an optional `wire=1` study for narrow guardrail strips. [Inspect the 4,445 m approach](http://127.0.0.1:8711/growth.html?mode=split&ref=v9&fields=1&woods=1&paving=1&width=982&m=4445&yaw=31&pitch=-7&fov=81&wire=1). Compare at 3,995 and 4,405 m too. The goal is to retain the shape and apparent weight of a cable when its projected width falls below one pixel. The original stage, placement, collisions and surveyed profiles are unchanged. This is a browser rendering experiment.

## Evidence from movement

A private 72 km/h review sampled nine 15-frame clips at 24 Hz. The two variants differed only in the range of 192 distant trees. All 135 camera pairs and their active cells matched. The reported 270 settled repeats and 18 settled split checks passed. A camera step advances roughly 83 cm, enough to shift a nearby feature by many pixels. The largest change caused by the distant trees was in column 9, row 1 of the 16 × 9 grid at 4,445 m. In the CPU projection its returned silhouettes were about 1,215 m away. Camera rotation alone accounted for about 19.6 pixels of movement through that block. The near-field signals below occurred in both versions.

A separate depth replay projected the signed terrain and tree meshes, assigning a material or tree identity to each pixel. At 3,995 m roughly 23,100 pixels moved into or out of road paint in one step. At 4,405 m about 13,350 changed to or from the shared metal and post materials. Neither step changed a visible tree identity through a model switch in this approximation. The replay excludes ground plants, shading and wind.

A second replay varied capture rate over ±2.5 m around each crossing. For pixels on the selected material, the CPU reconstructed the surface position from depth, projected it into the previous camera and checked a one-pixel neighbourhood. Offscreen samples and likely foreground occluders were excluded. This is a single-sample geometric diagnostic. The visitor's browser may use multisampling.

| Station and material | Mean pixels changing material per step at 24 Hz | At 60 Hz | Prior material found within 1 px at 24 Hz |
| --- | ---: | ---: | ---: |
| 3,995 m, road paint | 19,403 | 8,858 | 99.8% |
| 4,405 m, cable and metal | 8,587 | 3,842 | 99.2% |
| 4,405 m, guardrail posts | 4,782 | 4,768 | 100.0% |
| 4,445 m, cable and metal | 2,500 | 1,478 | 93.5% |

Increasing the sampling rate reduces some apparent changes. The posts can still move farther than their width in a single step. The more promising target was the thin metal at 4,445 m. At 24 Hz, no eligible sample below 10 m lost its material within one pixel, while 621 of 2,296 samples at 20–30 m and 140 of 453 at 30–50 m did. At 60 Hz those two fractions remained about 25% and 34%. The first replay measures a shared material. The intervention below uses a much narrower identity check.

## Why fractional coverage

The iRacing team describes resolve filtering and multisample count as separate quality controls. That distinction suggests measuring the quality of pixel coverage before increasing geometry cost. [iRacing 2025 Season 1 graphics notes](https://support.iracing.com/support/solutions/articles/31000174324-2025-season-1-release-notes-2024-12-09-03-)

Chan and Durand describe evaluating line coverage over an area large enough to reach every affected pixel. This study uses the same screen-space principle with the projected, finite quadrilateral and a pixel-sized box filter. [Fast Prefiltered Lines, GPU Gems 2](https://developer.nvidia.com/gpugems/gpugems2/part-iii-high-quality-rendering/chapter-22-fast-prefiltered-lines)

Temporal filtering is a separate option. Polyphony Digital's example uses motion reprojection to stabilize reduced ray-tracing buffers. Applying history here would also require handling occlusion, direct station jumps, changing weather and the two sides of a comparison. This trial has no history. [Rendering Technology Behind Gran Turismo 7, slide 91](https://cdn.polyphony.co.jp/SIGGRAPH2023_RenderingTechBehindGT7.pdf#page=91)

## Exact scope

- The builder checks the private civil survey, Detailed visual mesh and V9 index. It reconstructs all 61 original slot 31 packet sections and compares their bytes with the signed preview. The registration identifies 232 guardrail runs, each with four strips.
- Of the 24,918 source quads in this material, 914 fence and utility-wire quads are excluded. Another 28 guardrail quads span multiple stream cells and stay in the ordinary draw. The study stores 23,976 intact quads across 59 cells.
- The original model's heights range from 25.932 to 26.016 mm. This width describes the registered model. It has no independent field measurement in this study. A 44-byte record preserves both upper endpoints, both lower elevations, original texture coordinates and the second face normal. The builder rejects nonvertical ends, changed material, winding or incomplete faces.
- Only original packets in the candidate colour pass can transfer a full strip quad. The screen test excludes strips near an edge-on view, outside the viewing volume and outside approximately 9–70 m of forward depth. The upper endpoints must be between 9.03 and 69.97 m. The camera must be more than 0.5 m from the vertical plane. Alternate civil packets, posts, fields, shadow draws and the reference half keep their original geometry.
- The ordinary material retains all other faces. After opaque surfaces and plants, a pixel-aligned rectangle invokes the shader over each selected projected quad. The screen-space rectangle sets the evaluation area only. The signed sum of four clipped edge integrals gives the original quad's area inside a pixel. The shader uses the original vertical plane for depth, applies the terrain material, sun and weather, then blends according to coverage. Farther midpoints are drawn first.
- After colour, the original indexed ranges replay both windings with colour writes disabled. This keeps the original depth samples for reflections and rain. The scissor remains active for isolated split views. Disabling the study restores the ordinary path without a cache rebuild.

## CPU accuracy

The repeatable check uses the actual JavaScript selection and 47 cameras. GEOS intersects the original projected polygons with each unit pixel and computes the union wherever multiple strips contribute. This is an independent area reference. The test compares a centre sample, an illustrative four-point rotated grid and the analytic approximation with alpha compositing. The grid is a model, and the browser's actual sample count and locations may differ. [Direct3D standard multisample patterns](https://learn.microsoft.com/en-us/windows/win32/api/d3d11/ne-d3d11-d3d11_standard_multisample_quality_levels)

| Camera set | Active / sampled | Centre error | Four-sample error | Analytic error | Analytic area bias |
| --- | ---: | ---: | ---: | ---: | ---: |
| Approaches, 982 × 552 | 21 / 21 | 55.82% | 13.55% | 1.23% | −1.22% |
| Other views, 982 × 552 | 12 / 18 | 48.68% | 12.98% | 1.11% | −1.10% |
| Reverse-oriented views, 1,408 × 792 | 4 / 8 | 60.53% | 15.91% | 1.44% | −1.43% |

Error is the sum of absolute coverage differences divided by total covered area. Bias retains the sign. In 101 pixel observations with more than 15% true coverage, the four-point grid retrieved less than 1%. The analytic method missed zero by this rule. It still slightly underestimates integrated area because blending two adjacent pieces can leave a deficit at a join. Worst absolute error was 0.282 of one pixel. The checker uses high-precision camera projection and float32 edge integration. It isolates projected geometry before occlusion, shading, display quantization and hardware depth tests. These are not pixel-colour or frame-rate predictions.

An isolated draw replay tested 4,087 poses including both directions with a mock GL sink. Every ordinary or deferred depth range covered its original indices exactly once. The mean active count was 102 quads per pose and the peak was 908. Buffer payload peaked near 1.15 MB. The most fragmented draw required 121 slot-related calls, including the coverage and depth passes. Monitor CPU overhead on tight bends. Abrupt activation near the depth limits, blend differences at strip joints and intersections with posts remain possible.

## Hardware footprint check

The private `wire1` recording used Chrome with D3D11 at a 1,002 × 564 drawing size. Each of its 12 poses was rendered with the option off, on, then off again. All 12 returned to the exact initial RGB values and draw counts. The eight views with no selected cable quads stayed identical throughout. Branch, tuft and plant counts were unchanged.

For each pixel with even a one-value channel change, an independent GEOS intersection checked for positive area inside at least one original projected quad. All **10,059** changed pixels were inside the original cable footprints. A bounding-box hit alone was insufficient.

| Timed station | Selected quads | Extra calls | Changed pixels | Largest absolute channel difference |
| ---: | ---: | ---: | ---: | ---: |
| 3,430 m, Fuji preset | 244 | 10 | 1,891 | 20 |
| 3,995 m | 444 | 11 | 3,214 | 27 |
| 4,405 m | 128 | 8 | 1,400 | 16 |
| 4,445 m | 400 | 9 | 3,554 | 21 |

These observations constrain the location and reversibility of the change. The static captures alone cannot establish that the cable is steadier through a turn. Effects beside posts, partial occlusion, rain and distance transitions need separate review.

## Reproduce privately

Use the committed environment, signed Detailed input, prior civil survey and local V9 preview. The default builder writes only under `.work/skyline/lab/wire/` and refuses to overwrite a different study. The area check uses that private output. Synthetic tests need none of the private data.

```powershell
uv run --frozen pytest -q tests/test_sky_wire.py tests/test_sky_wire_check.py
node --test site/sky-wire.test.mjs
uv run --frozen python -m integrations.sky_wire
uv run --frozen python -m integrations.sky_wire_check
uv run --frozen python -m integrations.sky_wire_check --captures
```

The final command requires the registered local PNGs and telemetry in `.work/skyline/lab/wire1/`. The private capture label 6 selects the Fuji preset at 3,430 m. All other labels are timed metres.

The optional `--publish-local` switch on the builder writes the same two files beneath the local generated preview. The header `lab-wire.json` is 8,270 bytes with SHA-256 `091c012c492f836a9ff3b3e4d41ac539e84123ac25fb25e1b38c7a87bd502ead`. The packet is 390,976 bytes compressed and 1,054,944 bytes decoded. The browser verifies both signatures before loading the optional shader.

For browser QA use +31° yaw, −7° pitch, 81° horizontal FOV, 1.4 m eye height and −1.45 m lateral offset. The unchanged V9 cells select 444 quads at 3,995 m, 128 at 4,405 m and 400 at 4,445 m. Try 330, 7,495 and 13,550 m as zero-selection controls. Check off, on and off again at fixed phase, both halves of a split, daylight, rain and moving views near the activation boundaries. Keep generated data and captures private.

## Interleaved timing

Eight rounds at each of six fixed views gave 192 timed draws in one warm context. Three views showed a difference and three were controls. Among the 24 blocks with visible changes, the median paired GPU increase was 0.061 ms. The 95th percentile of individual draw times increased from 5.77 to 6.71 ms. At 4,405 m the two draw orders disagreed by over 1 ms. The three empty views had a 0.019 ms median paired increase. This sample supports keeping the option available for review. It cannot establish an in-game frame cost.

## High-speed check on the updated Ridge drive

Seven clips at 100 km/h and 60 samples per second each covered 15 consecutive positions with a 31° yaw and a −7° pitch. Four clips activated the treatment. The 3,428 m clip joins the three earlier test bends. The three inactive controls were centred at 330, 7,495 and 13,550 m. All 60 active views repeated exactly. The motion detector raised no local warnings. The largest additional local change was 0.231 near 3,995 m. This test is too short to decide whether the treatment is preferable across the whole drive.

One of 210 initial comparisons failed. At 327.222 m the red channel of pixel (607, 261) changed from 80 to 79 in the first repeat and stayed there for the third read. No cable was selected at that pose. An independent projection put the nearest projected quad box at least 11.98 px from the pixel centre. All 210 settled comparisons, 14 split comparisons and their 14 settled repeats matched. The failed first comparison remains in the report. Leave the cable treatment optional.

```powershell
node scripts/sky_motion.mjs --name wire-final --base 'scene=tour' --variant 'wire=1' --at 330,3428,3995,4405,4445,7495,13550 --frames 15 --fps 60 --speed 100 --yaw 31 --pitch=-7 --phase 7 --advance --settled
```
