# Cloud light on the far hills

Compare [the Lake Ashi opening](http://127.0.0.1:8711/growth.html?scene=tour&cast=1&m=11940&yaw=-66&pitch=0&fov=81&phase=7) with [the same view without the far light](http://127.0.0.1:8711/growth.html?scene=tour&cast=0&m=11940&yaw=-66&pitch=0&fov=81&phase=7). Follow the opposing faces above the waterline. The summer sky is clear across this bank in the original sun setting. Directional light should separate the slopes. A moving dark patch on that bank would contradict this sky.

Try [Fuji](http://127.0.0.1:8711/growth.html?scene=tour&cast=1&m=3430&yaw=33&pitch=2&fov=81&phase=7) and [Mikuni](http://127.0.0.1:8711/growth.html?scene=tour&cast=1&m=6840&yaw=20&pitch=-4&fov=81&phase=7) for actual cloud edges. The [bend at 7,920 m in low sun](http://127.0.0.1:8711/growth.html?scene=tour&cast=1&m=7920&yaw=31&pitch=-7&fov=81&phase=7&sun=low) is the main stress case. For off/on testing, compare the same Tour scene with only `cast` changed. A V9 split compares many effects at once.

## Method and limits

This private study is an original display-space treatment. The vegetation, survey, collision, game files and existing [near light](SKY_CLOUDLIGHT.md) keep their previous behavior. The cloud shape, sky registration and apparent movement come from the preview's procedural dome. They represent illustrative weather. No observations establish these weather conditions on a particular drive.

Crytek shows how projecting sunlight in world space maintains coherent shadows as the camera turns. [Real-time Atmospheric Effects in Games, figures 5–6](https://advances.realtimerendering.com/s2006/Chapter6-Real-time%20Atmospheric%20Effects%20in%20Games.pdf#page=11). Sucker Punch separates sky-visible fill from the contribution of reflected directional light and varies the latter with cloud shadow. [Real-Time Samurai Cinema, Adding Sun/Moon Bounce](https://advances.realtimerendering.com/s2021/jpatry_advances2021/index.html). Here the dome affects only the directional term on the [existing distant landscape](SKY_DISTANCE.md). This approximates the contrast change between a lit fold, its opposite face and a clouded slope.

1. For local east, north and up metres, intersect the sun ray at the existing zero-height datum. For position `P` and unit sun direction `S` this gives `P.xy − P.z × S.xy / S.z`. Reuse the near frame and the dome's wind phase. Check that both transforms agree before drawing.
2. The dome's bounded horizontal projection lets a 16 × 16 grid cover even the most distant slope. A five-point weighted aperture uses the existing cloud alpha. The boundary samples stay on their limiting edge to prevent false cloud rims where the projection saturates. Four neighbouring samples give the receiver opacity. The same coverage applies along a sun ray, regardless of the viewer.
3. Weight the local slope response before atmospheric haze, existing exposure clamps and snow. Clear light increases contrast around the response of a horizontal face. Thick cloud softens it. This adds a bounded term between −0.0415 and +0.056 to the existing illumination. Keep the authored terrain variation. Preserve the sky, road, near vegetation and slot 21 water material.
4. Both the camera distance and the separation measured on the sun-projected plane have to exceed 640 m. The effect rises smoothly to full strength by 1,150 m and about 941 m respectively, then falls away from 6,600 to 14,500 m of camera distance. The same weather ceiling as the near light reduces the effect to zero in mist or full overcast.

## Integration

The local viewer option is `cast=1`, with the cloud dome, cloud light, clouds, distant landscape and aerial perspective active. Prepare the existing dome frame first. Use `castFrame(field,axis,state,frame)` on that result, then `bindCast(gl,program.p,lighting.cloudLight)` after the normal cloud binding. A reference or disabled frame clears the extra light. Use `cloudLightGLSL`, `castShader` and then `distanceShader` in that order in the candidate ground fragment. Add `castFold(pt,d,side)` to the expression inside the existing local lighting clamp in `skyDistance`. That call already limits the operation to the candidate side of slot 38.

The packet is 256 bytes in memory, four byte-sized opacities per unsigned word. The terrain fragment adds 16 unsigned four-component uniforms and a three-component origin and strength. It uses no new texture unit, geometry, program, pass or network transfer. A fixed sun and wind phase allow different cameras to reuse the same table.

## Browser review

The private 1,002 × 564 WebGL 2 checks compared the same candidate with only the distant light disabled, enabled and disabled again. The reports agree on draw calls, triangles, plant counts, branch detail and tufts. All 32 final PNGs matched the corresponding initial PNGs byte for byte. Count a changed pixel when any RGB channel differs between the first two images.

| Private set | Views | Changed pixels, total | Largest absolute RGB channel change out of 255 |
| --- | ---: | ---: | ---: |
| `cast1` daylight | 14 | 207,329 | 10 |
| `cast1low` low sun | 13 | 199,153 | 11 |
| `cast1mist` mist | 5 | 0 | 0 |

For the fixed camera at the 11,940 m lake opening, daylight brought out the left folds without a strong dark stripe. The 5th, 50th and 95th percentiles of luma change over the 36,052 changed pixels were −2.72, +2.86 and +6.07 in 8-bit code values. The 13,540 m ridge gave −3.93, +1.93 and +5.86. Under low sun both median values were −1.93. These use the weighted RGB difference with weights 0.2126, 0.7152 and 0.0722. The separate timed 11,940 m road view faces elsewhere and was unchanged in both sets. The 7,920 m low-sun capture had no obvious band on the lit fold at this resolution. The camera setup differs from the CPU sample below.

A separate `castcost` run at 3,430, 4,400, 6,840, 7,920, 11,940 and 13,540 m used 36 counterbalanced four-draw groups, 72 control and 72 candidate GPU samples. The paired median difference was −0.0023 ms and the 95th percentiles were 4.967 and 4.911 ms respectively. Exactly half the paired differences were positive. The test did not resolve a consistent cost or speedup. The timed 11,940 m camera serves as a no-change control.

These are fixed views. The comparison leaves temporal continuity and wet reflections open. Keep the narrow cloud edge at 7,920 m on the moving checklist.

## CPU replay

Run from the repository root with the private V9 preview and summer cloud packets already present. The ordinary JS tests use synthetic fields and work without those packets.

```powershell
node --test site/sky-cast.test.mjs site/sky-cloudlight.test.mjs site/sky-distance.test.mjs
$env:TOUGE_CAST_REPLAY = '1'
node --test site/sky-cast.test.mjs
.work/tools/uv.exe run --frozen pytest -q -s tests/test_sky_cast.py
```

The private replay uses the original terrain depth pass at 320 × 180, an 81° horizontal field of view, eye height 1.4 m, lateral offset −1.45 m, phase 7 s and wind 0.25. Each view runs with original, overhead and low sun. The test compares the compact table to the direct dome lookup from each receiver. It omits plant occlusion, hardware sample coverage and downstream materials.

The 135,444 visible slot 38 samples at 640–14,500 m gave mean absolute opacity error 0.0071 and a peak of 0.3386. The largest discrepancy was a narrow edge about 1,035 m away at the 7,920 m low-sun bend. The filtered projection gave 0.613 against 0.952 for the direct sample. This approximation deliberately loses narrow gaps. Check moving views before extending its use.

| Timed station | Yaw and pitch | Visible slot 38 samples at 640–5,500 m | Original sun opacity, p05–p95 | Added fold term, p05–p95 |
| --- | --- | ---: | ---: | ---: |
| 3,430 m | +33°, +2° | 1,978 | 0.000–0.998 | −0.0157 to +0.0246 |
| 4,400 m | +31°, −7° | 6,446 | 0.988–0.998 | −0.0163 to −0.0002 |
| 5,700 m | −16°, −6° | 0 | — | — |
| 6,840 m | +20°, −4° | 602 | 0.000–0.998 | −0.0211 to +0.0165 |
| 7,920 m | +31°, −7° | 3,963 | 0.000–0.998 | −0.0415 to 0.0000 |
| 11,940 m | −66°, 0° | 6,224 | 0.000–0.000 | −0.0326 to +0.0442 |
| 11,944 m | −66°, 0° | 6,173 | 0.000–0.000 | −0.0320 to +0.0442 |
| 13,540 m | −50°, −2° | 8,761 | 0.000–0.000 | −0.0415 to +0.0422 |
| 13,550 m | −31°, −7° | 5,331 | 0.000–0.000 | −0.0415 to +0.0316 |

The fold numbers describe the shader input before clamping and atmosphere. The last four views exposed 1,324, 1,365, 2,132 and 382 water samples respectively. In each view the water and the visible banks had zero opacity at the 5th and 95th percentiles under original and overhead sun, and 0.998 at both percentiles under low sun. This limits how much the moving dome can change Lake Ashi. The test reads the water positions only as projection controls.

A single local Node run measured 900 warmed rebuilds, 300 per solar setting, advancing 50 ms per step from second 63 across the 64 s loop. Median and 95th percentile additional CPU times were 0.156 and 0.250 ms. Reusing the table measured 0.001 and 0.003 ms. The largest change in one stored opacity between successive steps was 1/255. These measurements cover CPU preparation only. They do not establish frame rate or rendered continuity.
