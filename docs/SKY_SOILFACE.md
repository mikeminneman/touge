# Skyline dirt projection

This optional local viewer study targets the compressed soil grain on steep faces in the V9 terrain. It changes where the existing texture is sampled. It leaves triangle boundaries, plant roots, depth, normals, light and the original material coefficients alone. V9 remains the control.

## Inspect these views

Open [the 6,450 m left bank](http://127.0.0.1:8711/growth.html?mode=after&ref=v9&fields=1&soilface=1&m=6450&width=982&yaw=-31&pitch=-7&fov=94&phase=7) and toggle **Steep dirt banks** while leaving fields on. This link isolates the study. The full Tour preset also includes other effects.

Use a 982 × 552 Tour preview with the left driver camera, 94° horizontal field of view, −31° yaw, −7° pitch, −1.45 m lateral offset, 1.40 m eye height and phase 7. Hold the camera, wind and weather fixed while comparing the enabled trial with the same candidate before and after. The coordinates below are pixels from the top left, with an exclusive upper bound.

| Timed distance | Region | What to inspect |
| --- | --- | --- |
| 6,450 m | x 201–309, y 325–450 | Nearly vertical soil under the dark rise. Follow the grain up the cut and check the sharp transitions at the bottom. |
| 2,150 m | x 240–389, y 230–356 | Check the exposed dirt beneath the pale horizontal straw. The wisps themselves are independent. |
| 9,600 m | x 418–524, y 226–294 | Smaller change near the inside bend. The scalloped outline should stay fixed. |
| 4,650 m | x 120–311, y 40–149 | Negative control. The exposed upper bank is mixed ground in slot 1. This camera has no near slot 13. |
| 950 and 2,500 m | (107, 540) and (216, 339) | Near-horizontal dirt. Check the immediate 15-pixel neighbourhood at 2,500 m and the visible part of the 30-pixel neighbourhood at 950 m. |
| 0 m | (936, 249) | Held dirt inside the start reserve. The near patch occupies only a few pixels here. |
| 6,800 m | (502, 351) and (177, 543) | Compare the affected steep face with an unaffected near-horizontal face in one view. |

The soil can appear behind vegetation. Pixel coordinates refer to the terrain intersection before plant occlusion. Also compare both tolls and the whole untreated side of a split. Look for isolated triangles changing more than their neighbours. Panning should leave the material attached to the bank. The shader does not treat an exposed silhouette or repair a misclassified face.

## Why the board-like straw remains

At 2,150 m, four pale strokes line up with model 28, the original straw mats. Their projected roots at (41,442), (305,330), (117,347) and (263,261) agree with the terrain depth within 4 mm along the corresponding camera rays. A CPU replay of the near model and its opacity mask puts the median visible part about 1.2–1.8 cm ahead of the bank. The long and narrow scale of these assets is a separate art issue. Altering bank geometry to cover them would change a surface already aligned to their roots.

## Material contract

The existing material computes projected coordinates from local east, north and up in metres. Its base plane adds 0.12 times local elevation to east and 0.11 times elevation to north. That mapping compresses detail when a slope faces the projection direction. For unit face normal **f**, the local area ratio before the common texture scale is the absolute dot product of **f** with (−0.12, −0.11, 1). A value of one represents an undistorted area scale. It does not guarantee equal scale along every axis.

The trial samples the same soil on two upright planes. Fourth-power weights from the interpolated normal keep the projection tied to the surface. A smooth slope gate favours steep cuts and a second gate requires an improvement on the physical face, derived from signed screen gradients. The shader adjusts only the 0.86 share of soil, using its existing 0.51 repeat rate, tint and regional multiplier. The other material components and all downstream shading stay intact. The `sun` argument keeps the common material interface and has no effect on these coordinates.

The method follows the projection principle described by [NVIDIA in GPU Gems 3, chapter 1](https://developer.nvidia.com/gpugems/gpugems3/part-i-geometry/chapter-1-generating-complex-procedural-terrains-using-gpu) and [Epic in WorldAlignedTexture](https://dev.epicgames.com/documentation/en-us/unreal-engine/texturing-material-functions-in-unreal-engine#worldalignedtexture). No external imagery or material assets enter the pass.

The shader applies only to the candidate side, with fields active, a valid V9 field page and a pure, zero-mask dirt face in slot 13. It respects the six civil reserves and their 3 m falloff. The correction fades from 18 to 40 m. It does not reinterpret the vegetation confidence channel or grant any additional planting or litter rights. The stronger litter support check excluded all three near dirt patches.

Call `soilFace(rgb,xyz,norm,foliageSun,dist)` after the other ground detail under the uniform trial switch and flat material ID. Keep the per-pixel split and distance checks inside the function. It computes derivatives before taking any per-pixel branch and uses them for mip selection throughout. The upper cost on a qualifying fragment includes three extra filtered soil samples, one page check and reconstruction of the existing material multiplier. It adds no new textures, mesh uploads or draws.

## CPU evidence

The private camera audit used original V9 packets, triangles and smooth normals, the existing shoulder registration and a software depth buffer. It excluded foliage occlusion. A bilinear level-zero sample of the actual 128 × 128 soil map gives the following diagnostic. The weighted area is a proxy for texture stretch. It averages the component projections and cannot measure screen sharpness, anisotropic filtering, weather or final display contrast.

| Timed distance | Dirt hits in region | Median original area ratio | Median trial area ratio | Mean change before lighting, RGB in 8-bit units |
| --- | ---: | ---: | ---: | --- |
| 6,450 m | 11,712 | 0.21 | 0.88 | −0.20, −0.20, −0.12 |
| 2,150 m | 9,774 | 0.50 | 0.70 | +1.01, +0.89, +0.91 |
| 9,600 m | 2,933 | 0.39 | 0.40 | −1.16, −1.18, −1.15 |
| 4,650 m | 0 | — | — | No contribution |

The physical-face test rejects area loss in exact arithmetic. Its local veto can introduce a difference between two adjoining faces with the same smooth normal. The geometric teeth at 6,450 and 9,600 m and the bare mixed bank at 4,650 m remain separate survey and modelling questions.

## Ground evidence

To check whether the exposed triangles also follow the measured terrain, sample each region above on the camera grid at x and y equal to 1 modulo 3. Use slot 13 for the dirt and slot 1 for the 4,650 m upper bank. Compare each hit with the registered 2019 Virtual Shizuoka LP Ground class-2 returns in projected east, north and elevation, in metres. The [verge fitting routine](../integrations/sky_shoulder_direct.py) uses up to 32 points within 0.85 m. It requires a nearby return, enough surrounding samples and a well-conditioned plane with RMS below 0.10 m. The final shape comparison requires less than 0.16 m height difference and less than 15° between the measured plane and physical face.

| Left bank | Ground sheet | Pixel samples | Sufficient fit | Both shape checks | Median display minus fit | Median angle difference |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| 2,150 m | 08MF7098 | 1,084 | 601 | 83 | +0.21 m | 17.8° |
| 4,650 m | 08MF8038 | 2,231 | 1,380 | 812 | −0.09 m | 5.6° |
| 6,450 m | 08MF8089 | 1,287 | 110 | 0 | +0.41 m | 52.3° |
| 9,600 m | 08MF9150 | 316 | 194 | 0 | +0.54 m | 63.3° |

Medians refer to the sufficient fits. Neighbouring pixels reuse many of the same ground samples. These numbers describe the selected image patches, with no claim of statistical independence. The registered shoulder crop covers the 9,600 m region. At the other three views the [read-only sheet crop](../integrations/sky_shoulder_las.py) was repeated around the actual projected hits to include all surrounding returns. No terrain was moved. The disagreement at 6,450 and 9,600 m merits a dedicated joint road and bank survey. A local least-squares plane close to a cut may include the adjoining shoulder. Neither this plane nor the soil projection provides authority to change its shape or permit new roots.

## Matched browser checks

The original projection study used 18 off / on / restored sets at 1,002 × 564. All 18 restored PNGs matched the original bytes. Every triangle, draw, branch, tuft and plant count in the frame reports was unchanged. Eleven images stayed identical throughout. The three near-horizontal patches at 950, 2,500 and 6,800 m remained unchanged. Other dirt faces in the 950 and 6,800 m views did respond.

| Left view | Changed pixels | Fraction of frame | 95th percentile of the largest RGB difference, on changed pixels |
| --- | ---: | ---: | ---: |
| 6,450 m | 46,597 | 8.25% | 9 / 255 |
| 2,150 m | 69,856 | 12.36% | 8 / 255 |
| 9,600 m | 5,274 | 0.93% | 8 / 255 |
| 4,650 m | 0 | 0% | — |

On the two most compressed faces the broad vertical streaks broke into shorter grains. To check directionality, the study compared the 75th percentiles of absolute brightness change per metre along the old compression axis and its perpendicular. At 6,450 m this ratio went from 0.42 to 1.07 across 9,519 samples. At 2,150 m it went from 0.71 to 0.94 across 7,242 samples. Only 13 points qualified in the 9,600 m window, so that view needs visual review.

For that diagnostic, project (−0.12, −0.11, 1) into the triangle's tangent plane and normalise it. Take the cross product with the face normal for the second axis. Convert centred brightness differences to metres by solving for the two components using the corresponding world-position differences. Use RGB weights 0.21, 0.72 and 0.07. Keep a centred sample only if all four neighbouring terrain hits have the same triangle, the old area ratio is under 0.6 and the soft projection weight exceeds 0.4. These are matched image measurements before any manual exclusions for overlying vegetation. Directionality by itself cannot establish realism.

The separate `facecost` run compared the original projection in six interleaved rounds per camera at 982 × 552, four samples and 81° horizontal field of view. Four of six cameras exposed the change. Across their 24 paired groups the median difference in GPU draw time was +0.003 ms. The 5th and 95th percentiles were −0.449 and +0.516 ms. Reversing the draw order reversed the sign of the median difference. This run cannot resolve a consistent extra cost. It covers only the first projection in this viewer.

## Soft projection

The first trial took derivatives of the full interpolated east, north and up coordinates. At the lower left of the 6,450 m camera, the nearest dirt is about 3 m away but the local northing is about −4,273 m. Adjacent representable 32-bit northings are about 0.49 mm apart. Subtracting nearly identical northings can change the sign of a marginal area difference. In this view 821 changed pixels fell further than a neighbouring pixel from the ideal projection mask, inside the original slot 13. They were concentrated at x 0–41 and y 432–563.

The alternate `soilfaceSoftShader` exports `soilFaceSoft` with the same arguments. It reconstructs local coordinate derivatives from reciprocal clip distance using the existing right, up and focal uniforms. This assumes a zero-origin viewport, square pixels, the standard perspective camera and a clip W equal to forward distance. The split uses a scissor inside the original viewport. A different projection must be verified before reuse. A gradual physical-face gate between 0.002 and 0.14 replaces the first 0–0.08 interval.

With single-precision simulated gradients at the 6,450 m camera, the RMS error of the blend weight against the exact face went from 0.0489 to 0.00058. The comparison uses same-face pixel quads and each version's own gate. It estimates projection stability at that camera. It does not measure animation, game performance or drive safety.

The 20 matched views for this second study add cameras at 6,449 and 6,451 m. All 18 original reference images were reproduced exactly, and all 20 returned to their original bytes after switching the study off. The two measured directionality ratios stayed at 1.07 and 0.94. The 821 disagreements at 6,450 m fell to 35. A separate test still found 27 changed pixels in four camera views where every CPU subsample reported a near-flat dirt face. Twenty-three were at 6,451 m. The named flat control patches themselves stayed unchanged.

## Independent incline check

The third option, `soilfaceHeldShader`, calls `soilFaceHeld`. It uses the smooth version's projection and checks the local position cross product separately. A near-horizontal face with absolute vertical normal component 0.86 or greater keeps the original. A large disagreement against the new projection also preserves the original. Both checks fade before the cutoff. The direct measurement provides a broad veto only. It does not decide between two close projection estimates.

The subpixel diagnostic traces the foremost registered terrain triangle at 13 positions inside each changed pixel. Offsets are in pixels relative to the centre. Include the centre, all eight sign and axis permutations of (0.125, 0.375) and the four corners at (±0.48, ±0.48). Flag a flat interior only if all thirteen points fall in dirt and the absolute vertical component of each physical normal exceeds 0.91. An edge mixed with another material is reported separately. This conservative footprint helps distinguish edges from interiors. It cannot reproduce a particular driver's exact multisample pattern or all occluding foliage.

Across the same 20 views, 234,241 pixels changed under the third option. All had a projected dirt footprint. None were confined to flat faces, including at the mixed material edges. All 71 such differences in the second study were absent, comprising 27 interiors and 44 mixed edges. The directionality ratios at 6,450 and 2,150 m stayed at 1.07 and 0.94. All restores remained exact. The separate ideal projection-gain check still disagreed at 92 pixels on non-flat dirt across the 20 views. At 6,450 m it found 42 such pixels versus 846 in the first study. This stricter check uses gain estimates on the 13 individual taps, without the one-pixel neighbourhood allowance used above. Small isolated differences around folds remain possible.

## Recheck

Run from the repository root. The default tests are independent of generated files.

```powershell
node --test site/sky-soilface.test.mjs
```

For a local replay, make the signed V9 preview available under the existing generated viewer directory. This reads the index, soil and terrain packets without touching the game.

```powershell
$env:TOUGE_SOILFACE_REPLAY='1'
node --test site/sky-soilface.test.mjs
Remove-Item Env:TOUGE_SOILFACE_REPLAY
```

The replay checks the registered files and verifies 75 dirt sections, 26,628 triangles and 49,293 packed vertex records. Every dirt record has a zero mask and falls on a known field page. Section membership is a reconstruction category. It does not establish the actual composition of the roadside soil.
