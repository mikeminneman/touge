# Moving sunlight under the summer sky

The local preview already projects Touge's own cloud volume onto a hemisphere. The optional cloud light study uses that same hemisphere for the illumination of the road, vegetation and nearby terrain. A break in the clouds can light the next bend while the current verge sits in shade. Check the dark roadside, the crest ahead and the cloud edge in one moving view.

## Rendering references

Guerrilla describes its work connecting regional cloud cover, animation, light and weather transitions in the Decima engine. This informed the decision to reuse one authored cloud field for the visible sky and the illumination below. [Nubis, Guerrilla Games](https://www.guerrilla-games.com/read/nubis-authoring-real-time-volumetric-cloudscapes-with-the-decima-engine).

Epic documents directional cloud shadows and the trade between map resolution and the radius of coverage. This study uses a compact patch of samples centred near the driver with a soft transition back to the original lighting at distance. [Volumetric Cloud Component, Epic Games](https://dev.epicgames.com/documentation/unreal-engine/volumetric-cloud-component-in-unreal-engine).

Polyphony Digital describes how Gran Turismo 7 ties the atmosphere and weather to the location of the circuit. Our study uses the local Hakone terrain and the existing preview sun settings. The summer cloud coverage, apparent height, position and motion are artistic choices. [Gran Turismo 7 weather overview, Polyphony Digital](https://www.gran-turismo.com/sg/news/00_1796083.html).

## Registration

The only input is the existing [summer cloud bake](SKY_CLOUD.md) with its original RGB lighting channels and alpha. `cloudField(bytes)` retains a one-MiB alpha plane from the approved 2,048 × 512 map. It reproduces linear sampling across the north seam, vertical clamping and the sky opacity curve. The sky shader keeps its one existing texture lookup.

Use the same local east, north and up metres as the driver camera. The virtual sky plane is 4,096 m above the local datum. The centre of projection is (−768, −9,472, 0) m. This intentionally gives the northern cuts broken light, leaving a clearer stretch toward Lake Ashi. The effective plane height is a perspective choice for the hemisphere. The source volume retains its own original dimensions and lighting.

For receiver position `p` and the viewer's normalized sun direction `s`, the common cloud point in plan is

```
p.xy + (4096 − p.z) × s.xy / s.z
```

The sky evaluates the same expression for each viewing ray. Rays near the horizon ease back to the existing dome to protect distant silhouettes. The three solar axes remain above this transition. A shallow ellipse aligned to the wind gives the cloud field a seekable 64-second loop. Phase, wind and the receiver position are sufficient to reconstruct the effect. Pausing, jumping or turning the camera does not require simulation history.

On the CPU, a 3 × 3 weighted aperture softens each of 144 shadow samples. The 128 m lattice stays fixed in world space and moves its active window in whole cells. Height is accounted for along the sun ray. A tree and its location projected onto the road along that ray share the same light. The fragment stage interpolates four samples. Shadow strength fades between 384 and 640 m in projected ground distance. Inside the closer radius, grid changes leave a stationary point's coverage unchanged. Reusing a static window avoids another grid evaluation and upload while stationary.

The strongest cloud can remove 44% of the direct beam. A fully shaded fragment keeps its existing illumination. The multiplier eases back to one as the shower deck closes, allowing the existing overcast and fog treatment to take over. The water pass keeps its own material response. Weather, grip, road geometry, game files, shadow casters and foliage masks remain unchanged.

## Integration

- Build the field once from the validated uncompressed alpha-bearing packet in the existing sky loader.
- Prepare one `cloudLightFrame(field, view.eye, light.sunAxis, state, light.cycle)` for the proposed side when both `clouds` and `cloudLight` are active. Supply null to other passes, particularly a V9 split reference. Bind it through `bindCloudLight(gl, program.p, frame)` after selecting each program. A null frame resets the switches.
- Include `cloudSkyGLSL` in the candidate sky. Use `skyCloud(sky, cloudRay(d), skyMode)` after the clear sky calculation and before the existing weather treatment.
- Include `cloudLightGLSL` in the trial terrain and plant fragments. Apply `shade = cloudBeam(shade, xyz)` to terrain except water after local visibility and before `coveredSun`. Apply `light = cloudBeam(light, xyz)` before storing the direct term for foliage. Keep the existing depth and alpha paths.
- Terrain and vegetation each use 36 packed vectors plus two transform uniforms. The sky uses one extra vector. There is no new shader sampler, GPU texture, draw, downloaded packet or per-root value.

## Local replay

```powershell
node --test site/sky-cloudlight.test.mjs
$env:TOUGE_CLOUD_REPLAY='route01'
node --test site/sky-cloudlight.test.mjs
```

The optional second check reads the cameras of an existing private [motion review](SKY_MOTION.md), verifies the V9 stage ID and validates the original compressed cloud packet digest. It uses only the camera and phase records. The original `route01` run retains its own one-pixel repeat warning. No image from that run is used to estimate lighting.

For 504 driver poses and wind 0.25, the CPU replay compared each filtered shadow lookup with the visible cloud opacity in the corresponding direction of the sun. The table reports the fraction of the original direct beam retained and the mean and peak absolute differences in opacity. It also shows the largest difference in beam multiplier over successive 2 m steps within a clip.

| Sun | Mean beam | Mean opacity error | Peak opacity error | Largest step |
| --- | ---: | ---: | ---: | ---: |
| Original | 0.879 | 0.0090 | 0.1047 | 0.0030 |
| Overhead | 0.861 | 0.0100 | 0.0959 | 0.0016 |
| Low | 0.799 | 0.0223 | 0.1387 | 0.0030 |

These are CPU agreement checks. The coarse aperture intentionally softens narrow gaps and the projected sky can stretch as the eye moves away from its centre. Check 92 m and 483 m for cloud distortion, 950 m and 3,430 m for changing light, 4,800 m and 5,700 m for shaded shoulders, 7,269 m under the overhead sun and 8,340 m under low sun for openings. The driver should find near-full direct light by 11,940 m. Verify the time wrap, active split and GPU cost on the intended browser before selecting a default.

## Dome option for preserving cloud shape

The first moving plane pulled cumulus clouds into diagonal streaks above Fuji at 3,430 m. This happened at all three sun settings. The change in projected direction near the horizon stretched one angular axis more than the other. A different cloud texture would still suffer the same distortion.

The dome option uses a conformal transformation of the upper hemisphere. It associates a two-dimensional shift `c` with the point where the observer's solar ray meets local zero height. The same projection registers terrain and foliage samples. Bounded east and north offsets vary smoothly with position around (768, −1,120) m, with the existing phase and wind controlling drift. For unit direction `d`, extend `c` with a zero vertical component and normalize the following vector.

```
(1 − dot(c,c)) × d + 2 × (1 + dot(c,d)) × c
```

This is a disk automorphism expressed on the sphere. Its horizontal and vertical angular scale at each point are equal. The horizon remains a horizon. Apparent clump size and position can still change. The sky and ground samples both use this equation. Wind pauses and wraps as in the plane option. The shift stays below 0.323, bounding local angular magnification and reduction to less than a factor of two.

Use `cloudDomeFrame` on the alternate path with `cloudDome` and `clouds` enabled. Include `cloudDomeGLSL` after `cloudSkyGLSL` and pass `cloudDomeRay(d)` to the sky lookup. The fourth component of the existing shift selects the projection. The disabled and plane paths delegate to the unchanged original function. There are no additional uniforms, texture units or geometry passes. The terrain and foliage continue to use the same `cloudBeam`.

The CPU check at the Fuji opening used 2,051 rays above a vertical component of 0.09 in the 1,002 × 564 driver view. The 95th percentile ratio of principal angular stretches was 16.12 for the plane and 1.00 for the dome. The new projection preserved equal local angular scales in all 12 review views. The same private replay also evaluates the dome lighting against the filtered visual sky.

| Sun | Mean beam | Mean opacity error | Peak opacity error | Largest step |
| --- | ---: | ---: | ---: | ---: |
| Original | 0.805 | 0.0079 | 0.0754 | 0.0048 |
| Overhead | 0.897 | 0.0181 | 0.1816 | 0.0029 |
| Low | 0.854 | 0.0223 | 0.3221 | 0.0028 |

Sharp low-sun cloud rims have the greatest discrepancy between the broad lighting aperture and the single sky lookup. The peak occurred at 8,766.75 m. Compare the actual 8,340 m, 8,766.75 m and 10,269 m views. The change in cloud distribution under the dome is deliberate and is most apparent near Lake Ashi and the finish. Inspect atmospheric contrast at both ends of the stage before selecting a default.

## Matched browser captures

The local `dome1` study captured 23 views at 1,002 × 564 pixels, each with seven settings. The first three used the original sun and a stationary, plane or dome sky. Overhead and low sun each used a stationary and dome sky. For the 21 poses shared with `sky2`, all 84 stationary and plane comparisons matched exactly in decoded RGB. Calls, submitted triangles, tufts and plant counts were constant across the seven settings at each of the 23 poses.

At the Fuji opening, the plane produced long diagonal streaks. The dome kept the rounded cloud edges and shadowed base over the summit. To check this in the images, use the unobstructed sky rectangle spanning columns 72–929 and rows 0–151, counting from the top left. Take horizontal and vertical differences of display luma with RGB weights (0.2126, 0.7152, 0.0722), centred in the interior and one-sided at the border. From the two eigenvalues of the mean gradient outer product, divide their absolute difference by their sum. A value of one indicates edges all aligned in the same direction.

| Sun | Stationary | Plane | Dome | Mean darkening of lower third | Largest mean darkening |
| --- | ---: | ---: | ---: | ---: | ---: |
| Original | 0.437 | 0.767 | 0.463 | 3.68 | 11.52 at 4,800 m |
| Overhead | 0.396 | 0.775 | 0.426 | 3.84 | 14.08 at 4,400 m |
| Low | 0.458 | 0.776 | 0.443 | 3.78 | 14.99 at pose 12 |

The final two columns compare stationary and dome images over all 23 poses in 8-bit RGB levels, averaging the bottom 188 rows. This includes every visible surface in those rows. Under low sun, the mean drop was zero at 8,340 m, 6.28 at 8,767 m and 9.68 at 10,270 m. These stills favour the dome for cloud shape. Moving views, split consistency and GPU timings require separate checks.

## Moving comparison

The private `domemotion` pass compared the same fixed sky and dome at 12 clip centres using wind 0.25, a simulated 72 km/h and 20 Hz. Each clip advanced through the 64-second wrap. Both sets of 312 repeated-frame checks and both sets of 24 centre-frame split checks were exact. The 143 accepted timing samples per side recorded median and 95th percentile GPU times of 5.08 and 8.04 ms for the fixed sky, and 4.75 and 7.81 ms for the dome. These measurements cover a single serialized run. They cannot establish a speed improvement.

The [motion review](SKY_MOTION.md) retained 35 local difference flags and one camera curvature flag near Minami. The centres of 26 flagged tiles pointed high enough to sample cloud. At 8,340 m all 12 local flags followed a cloud along the upper row as the car turned. At the flagged locations the camera ray rotated 1.85–2.03° per metre. Holding that world direction fixed between consecutive poses, the change in dome lookup direction never exceeded 0.0072° there. Over all 12 clips the largest change in CPU direct beam at the driver's eye under the original sun was 0.000053 per metre. These results support keeping the sky registration unchanged. The outliers remain in the report for review, particularly the effects of moving road shadows and silhouettes. The clips do not cover every bend or lighting preset.
