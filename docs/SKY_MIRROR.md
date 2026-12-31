# Wet asphalt in the Skyline viewer

The optional reflection pass uses the driver's current picture. At 5,700 m the posts and the gap between hills appear in the road. At 12,670 m the edges of the booth and its canopy appear below the entrance. The lane markings stay distinct. These are local lighting studies, with no change to the measured surface, collision, grip, drainage or game weather.

## Compare one change

Open [the forest approach](http://127.0.0.1:8711/growth.html?m=5700&yaw=0&pitch=-5&mode=after&woods=1&fields=1&paving=1&weather=shower&mirror=1) or [the toll structure](http://127.0.0.1:8711/growth.html?m=12670&yaw=0&pitch=-5&mode=after&woods=1&fields=1&paving=1&weather=shower&mirror=1). Switch reflections off while holding the weather and camera fixed. The existing film, clouds and fog still apply. The split view is useful for comparing the complete scene to the original.

The caller selects 0.55 strength for clearing rain and 0.82 for a rain cloud. Dry and mist skip the pass. The viewer requests a depth buffer and stencil. A visible 24-bit depth plus 8-bit stencil attachment enables traced reflections. Other depth formats use a quieter projected reflection without intersection testing. Missing depth, a clipped draw, a separate framebuffer or no asphalt in range skips the draw.

## Render order and envelope

1. Finish the *complete* candidate camera, including all vegetation. Copy the scene to one RGB image using [copyTexSubImage2D](https://developer.mozilla.org/en-US/docs/Web/API/WebGLRenderingContext/copyTexSubImage2D). If the source exposes a compatible depth and stencil format, transfer depth with nearest filtering at identical dimensions. The depth formats must match. [OpenGL ES 3.0.6, section 4.3.3](https://registry.khronos.org/OpenGL/specs/es/3.0/es_spec_3.0.pdf#page=211) and [WebGL 2 framebuffer operations](https://registry.khronos.org/webgl/specs/latest/2.0/#3.7.4) define these constraints.
2. Re-submit only visible asphalt slots 2 and 11. Cull draw ranges at 104 m in plan, then fade the per-pixel effect from 59 to 102 m. Reuse the exact main vertex shader. The depth test requires equality and writes stay disabled. Paint, vegetation, signs and other occluders already occupy their own depth samples.
3. Reflect the incident direction around the measured normal, with a small world-anchored variation. In this camera the depth value is 0.12 divided by forward distance in metres. Start the search away from the current pixel, walk up to 16 increasing steps and refine the first crossing four times. Reject points nearer than the receiver. Reduce confidence at depth discontinuities, grazing edges and the frame boundary.
4. Sample seven positions along and across the projected reflection. Vary spread and strength with the surface footprint and the rain shader's broad noise field. The result adds directional contrast to the existing sky term. It can darken asphalt under a tree and brighten it under a break in the canopy.
5. Restore the program, VAO, texture bindings, active texture, blend, depth function, depth mask and draw target before any overlay. Draw the clipped reference last in split mode. A reflection cannot borrow pixels from the dry reference.

Use `createMirror(gl).draw(view, tiles, report, {strength})` with one persistent instance per renderer. Passing `depth:false` forces the directional approximation for an isolated comparison. The report records `mirror`, `mirrorCalls`, `mirrorTriangles` and `mirrorBytes`. The cached pair remains until a resize or `dispose()`. The `resident` getter budgets 8 bytes per pixel for a full pair including possible RGB expansion, about 4.14 MiB at 982 × 552. The pass reuses two texture units.

## Local verification

The isolated test intercepted the local viewer's module request, with no new server or game access. It used V9 registration `bceeb93f22d4a11d`, Chrome on the laptop's RTX 3080, ANGLE D3D11, 982 × 552 pixels, 4× MSAA and a 24+8 depth and stencil attachment. Two weather settings at six poses gave 12 same-run comparisons. Every pixel in the split matched the corresponding half of the separately drawn frames. Binding checks and GL error checks passed. The projected-only comparison used the same poses.

| Timed m | Yaw / pitch | Extra draws | Submitted triangles | Median GPU ms | p95 GPU ms |
| ---: | --- | ---: | ---: | ---: | ---: |
| 480 | 0° / −4° | 5 | 13,623 | 0.532 | 0.984 |
| 5,700 | 0° / −5° | 8 | 18,430 | 0.659 | 1.049 |
| 6,850 | 0° / −5° | 4 | 18,978 | 0.781 | 0.797 |
| 8,340 | 0° / −6° | 7 | 14,852 | 0.263 | 2.237 |
| 11,250 | −5° / −7° | 4 | 16,655 | 0.410 | 1.021 |
| 12,670 | 0° / −5° | 2 | 6,067 | 0.204 | 0.939 |

The profiling harness alternated draw order for 36 stationary pairs at each pose and discarded the first six pairs. Across 180 non-disjoint GPU samples the reflection pass took 0.541 ms at the median and 1.048 ms at p95. The private captures, `results.json` and `profile.json` are in `.work/skyline/lab/mirror/test4/`. The measured file preceded an accounting-only change that exposes retained texture memory while toggled off.

Run `node --test site/sky-mirror.test.mjs site/sky-shadow.test.mjs` for the CPU checks. Include the two camera comparisons when changing road projection or lighting. In particular, an earlier mathematically equivalent vertex shader gave visible diagonal bands under an exact depth test. Using the identical vertex stage corrected those bands. An early attempt to blit a depth-only 24-bit buffer failed on this laptop despite a reported stencil size of zero. The final version only traces against a confirmed packed 24+8 format.

The screen cannot provide geometry outside its view or behind the frontmost surface. Thin vegetation and sharp silhouettes can shimmer, and the fallback cannot resolve true depth. The study makes no prediction about Assetto Corsa Rally rendering, moving-camera frame rate or actual water on this road.
