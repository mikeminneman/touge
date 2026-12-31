# Directional sunlight on Skyline
## Local validation

Run `node --test site/sky-shadow.test.mjs` for the coordinate frame, moving light raster, reverse depth, silhouette phase, float precision, shader controls and composition checks. The local GPU study used V9 registration `bceeb93f22d4a11d`, Chrome WebGL2 with multisampling, a 982 × 552 drawing buffer and an RTX 3080 Laptop GPU. The five views used 81° horizontal FOV, a 1.4 m eye and the driver position. All views included the woodland, field and paving options.

- The integrated viewer matched the corresponding independent half-images for both comparison references at five poses, two sun positions and both leaf settings. All 40 split tests agreed. Baseline, ground-only and toggle restoration tests also agreed within each run. The first run reproduced all ten archived control PNGs. A separate browser process with the leaf study active had small cross-run differences in the control images, up to 9 levels per channel. Use contemporaneous references for pixel comparisons.
- For a deliberately wrong diagnostic, forcing every caster card opaque at 11,222 m changed 117,976 pixels compared to the alpha-aware low sun. Of those, 65,163 changed by at least 12 levels in an RGB channel. The visible geometry stayed fixed.
- Re-rendering identical cameras with forced anchor shifts of 5 m on the two light axes or 16 m in depth changed at most 13 of 542,064 pixels by more than four levels across 50 tests. Forcing the coarser world origin 128 m to either side on each axis raised the maximum to 149 pixels across 60 tests. Some masked edges remain sensitive to floating-point precision.
- The measured sweeps advanced by one third of a metre per frame for 72 frames per preset and pose after warming the local packets. The isolated renderer used the original right-hand map for the reference and the solar replacement for Low. No stream requests were pending. The table reports the 95th percentile of GPU timer results in milliseconds.

| Timed metres | V9 original | Low | Low map updates in 72 frames |
| ---: | ---: | ---: | ---: |
| 8,340 | 10.69 | 8.30 | 7 |
| 11,222 | 18.68 | 19.36 | 6 |
| 11,742 | 5.81 | 6.08 | 6 |

The 95th percentile browser callback interval was 16.8 ms across these moving tests. GPU work at the Minami verge sometimes exceeded that interval. Local scheduling, rendering cost and the active plant mix varied during profiling. These are preview diagnostics and cannot predict ACR frame times. No native stage, game, texture package or physics changes are part of this study.

The local vegetation viewer can compare the ordinary V9 lighting with two synthetic sun positions. Use **Low** to look at overlapping stems, marks on the road and bank shadows. Use **High** to check small shapes close to their roots. These are art studies. Neither preset represents a measured day, hour or sun survey.

| Query | Bearing clockwise from north | Elevation | A vertical 6 m pole on level ground |
| --- | ---: | ---: | ---: |
| `sun=low` | 110° | 26° | 12.30 m shadow toward 290° |
| `sun=overhead` | 150° | 68° | 2.42 m shadow toward 330° |

Omit `sun` to use the existing lighting. Select the candidate or use Split. An unchanged 4.201 view and the bare-ground inspection stay available. Select **V9 · same plants** to isolate light from new vegetation. Leave wind, additional thickets and leaf transmission off for the first lighting comparison.

[Check the shadow edge at 5,700 m](http://127.0.0.1:8711/growth.html?m=5700&yaw=-16&pitch=-6&mode=split&ref=v9&woods=1&fields=1&paving=1&sun=low) or [compare the Minami plants at 11,222 m](http://127.0.0.1:8711/growth.html?m=11222&yaw=-39&pitch=-10&mode=split&ref=v9&woods=1&fields=1&paving=1&sun=low). Both links require the private local viewer and its V9 packets.

## Five checks on the drive

| Timed metres | Yaw | Pitch | Check |
| ---: | ---: | ---: | --- |
| 5,700 | −16° | −6° | Look for a broken edge from the eastern bank across the road. |
| 8,340 | 0° | −3° | Follow the centreline from shade to sun. The low preset can put this entire near turn in shade. |
| 11,222 | −39° | −10° | Compare the open gaps in the tall stems with their shadows and the bright tips behind them. |
| 11,742 | 0° | −4° | Inspect the two white lines for repeated stripes on the sloping asphalt. |
| 11,940 | −66° | 0° | Look for an attached trunk, soft leaf gaps and the limit of local shadows across the slope. |

## How the study works

- Work in local east, north and up metres. The direction points from the receiver to the sun. The camera, stage mesh, original plant placements, manual adjustments, collision and visible opacity stay fixed.
- Reuse the existing candidate 1,536 × 1,536 depth attachment and reverse-depth comparison on texture unit 2. The control keeps unit 1. There is no additional depth texture. Render the same terrain and plant lists that feed the existing shadow pass.
- The map covers a 120 m square facing the light, with a depth range of 256 m. Each projected sample is 7.8125 cm wide. Shadows remain at full strength through 42 m of eye distance and fade out by 57 m. The largest offset along either planar axis from snapping the centre is 2.5 m. That retains a 0.5 m margin at the outer fade.
- Place the map centre in light space on steps of 64 texels across and 16 m in depth. The first two steps equal 5 m. Camera yaw, pitch, zoom and roll do not turn the map. A fixed stem stays at the same fractional sample position and the same point in its four-by-four coverage pattern after a step. GPU coordinates use an exact multiple of 128 m for the world reference plus a small residual in light coordinates. Passing the entire ENU anchor as one float32 vector lost fractions of a millimetre on the long southern approach, enough to shift thin masked blades.
- Read opacity from the existing leaf and blade textures. A four-by-four ordered test uses filtered alpha and the original instance fade. Transparent areas cast nothing. Full coverage casts at every sample. The pattern is tied to light-map texels, independent of display resolution and animation time.
- Compare four bilinear depth samples around each receiver. Project the change in surface height across the taps using the road or bank normal. A conservative offset accounts for the depth spread of each bilinear footprint. Leaf folds take a separate small offset. This limits striped self-shadow on oblique paint, with a remaining tradeoff for very thin shadows.
- Only direct light disappears when blocked. The near surface keeps a cooler ambient term. The same sun vector changes the sky highlight and broad plant shading. These are display-space approximations. Colours, contact shading, material microdetail and directional shading inside the original texture art remain. The distant terrain gets a restrained directional tint. Tall trees beyond the local map do not cast onto the nearby stage.
- Use the current depth pass with an appropriate wind cache key when the independent wind study is on. The blades in that case may move slightly between depth-map renders. The static tests below use zero wind.

## Integration

`site/sky-shadow.mjs` wraps the ground, plant and sky shader pairs in memory. Pass `directional(vs,fs,kind)` to the scene compiler for each kind. The wrapper rejects missing or duplicated hooks so a future material edit cannot silently disconnect a depth or opacity calculation.

1. Compute `solarFrame(view.eye,state.sun,1536)` for the candidate and hold onto that frame through the draw. Missing or unknown presets return `null`.
2. After `useProgram`, call `bindSolar(gl,program,frame)`. Use `null` for original depth draws. Use the selected frame for the trial depth draw and restore it for the colour pass. The fragment program checks the divider.
3. Include the frame key in the trial cache together with the stream generation, tree option, habitat and wind state. Keying on the snapped light cell avoids unnecessarily moving the shadow raster when the driver steers. Keep the original contact origin independent.
4. When using the separate leaf treatment, pass `frame.basis.slice(6)` as the ENU sun vector. The `scatterLeaves` branch selects the transmission response. The alternate response uses the actual two-sided leaf plane projected against the sun.

## Design references

The fixed orientation and stable coverage follow the developer account of keeping shadows steady as the view rotates in [The Witness, Graphics Tech, Shadow Maps](https://the-witness.net/news/2010/03/graphics-tech-shadow-maps-part-1/). The light-space snapping follows Microsoft's [shadow depth map guidance](https://learn.microsoft.com/en-us/windows/win32/dxtecharts/common-techniques-to-improve-shadow-depth-maps). Hardware-filtered comparisons are described in [GPU Gems, Shadow Map Antialiasing](https://developer.nvidia.com/gpugems/gpugems/part-ii-lighting-and-shadows/chapter-11-shadow-map-antialiasing). Touge uses a single near map with its own coverage, preset and bias choices. The approach needs no imported game shaders or plant assets.
