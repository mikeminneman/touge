# A passing shower

[Watch the cycle at 5,700 m](http://127.0.0.1:8711/growth.html?m=5700&yaw=0&pitch=-5&mode=after&weather=shower&cycle=1&rain=1&mirror=1&woods=1&fields=1&paving=1&wind=0.7&sun=low&leaf=1&bank=1&broad=1) in the private Skyline viewer. For a still comparison, add `&phase=15` or `&phase=42`. The same settings work in split view. Leave out `cycle=1` for a steady shower. The optional rain particles and camera reflections have their own switches.

One preview second represents **one illustrative weather minute**. Drops, foliage and the camera keep moving at their usual speeds. The envelope repeats every 64 seconds. The cycle is an original lighting and material study. It makes no claim about recorded weather on this road, drainage capacity or available grip.

| Preview seconds | What to inspect |
|---|---|
| 0–6 | Shadows soften under approaching cloud before the first drops. |
| 6–14 | The road darkens. Coherent reflections strengthen as the surface wets. |
| 14–16 | Peak rain matches the steady shower. |
| 16–22 | Drops fade while water remains on the asphalt. |
| 22–27 | Most of the coherent reflection fades during runoff. |
| 27–42 | Light returns. Darker patches linger where shade and texture favour retention. |
| 42–64 | Only diffuse dampening remains. A breeze shortens this final stage. |

## Evidence and limits

The FHWA pavement experiments found strong effects of wind and solar radiation on drying. Their adjusted mean across test conditions was 31.6 minutes. The site's example time and shading response are design choices. Wind is a dimensionless slider, and the study does not calculate humidity, temperature or precipitation depth. [Harwood and colleagues, *Wet Weather Exposure Measures*, 1988, pp. 105–108 and table 24](https://rosap.ntl.bts.gov/view/dot/897/dot_897_DS1.pdf).

The five-minute runoff phase follows a modelling assumption in the WETTIME approach. It is separate from evaporation and varies in real conditions. [Western Transportation Institute, *Estimating Wet-Pavement Exposure with Precipitation Data*, Appendix A, pp. 90–91](https://dot.ca.gov/-/media/dot-media/programs/research-innovation-system-information/documents/f0016649-estimating-wet-pavement-exposure.pdf#page=101).

Sébastien Lagarde describes treating rainfall, wetness and accumulated water as independent controls. We separate clouds, drops, coherent reflections and diffuse darkening. A world-anchored texture variation and the current light visibility create a gradual retreat of the film. No new survey observations, persistent puddles or contact geometry are introduced. [*Dynamic rain and its effects*](https://seblagarde.wordpress.com/2013/01/03/water-drop-2b-dynamic-rain-and-its-effects/).

The [rain study](SKY_RAIN.md) suppresses new impacts under the toll roofs. Diffuse darkening and the [reflection study](SKY_MIRROR.md) still represent residual water across the road, including under cover. The cycle has no water transport, tyre paths or history of individual roof shadows. Real reflective coverage and evaporation can vary considerably from these examples.

## Implementation

`cycleFrame(phase, wind)` derives the full state from phase and wind without a previous frame or a per-camera wetness history. Resetting the clock, moving through a bend or seeking to a new location never restarts the shower. One four-component uniform covers cloud, rain, film and dampness. The material code is inactive when the uniform is absent, when `bindCycle(gl, program, null)` resets it or when the weather is outside shower mode. Rendering the cycle adds no sampler, render target or geometry pass. During the dry part the caller can skip both particles and camera reflections.

`node --test site/sky-cycle.test.mjs` checks the time ordering, 64-second seam, direct seeking, bounds, wind dependence and uniform reset.

## Review results

Eight low-sun views at 982 × 552 covered both plazas, the open bend at 11,250 m and shaded bends at 7,999.63 and 8,340 m. Forty static comparisons against the former shaders matched all image pixels in the final isolated WebGL run. The phase-zero and phase-64 views matched dry, and phase 15 matched steady rain. Two comparison wipes used the same camera with the original stage and the previous planting pass. Both matched their separate full views.

The first transition exposed an antialiasing artefact in the reflection pass. Even a vanishingly weak reflection used a resolved frame as the base colour on individual samples. Removing the reflection caused a change of 39 to 48 levels out of 255 on isolated edge pixels. Below 0.10 strength the pass now blends smoothly back into the original samples. The same five cameras showed at most one level of change from 41.999 to 42.000 seconds with foliage held still. The two static reflection strengths 0.55 and 0.82 bypass this blend.

The integrated renderer repeated the checks at 5,700, 8,340 and 11,250 m. All 15 static comparisons and all three sets of cycle endpoints and wipes matched. An independent instrumented pass checked restoration of colour, depth, stencil, texture, framebuffer, vertex array and blending state. The tests used Chrome with WebGL 2 and ANGLE on one RTX 3080 Laptop. They check the local preview only.
