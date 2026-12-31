# Road paint at driving speed

[Inspect the bend at 8.97 km](http://127.0.0.1:8711/growth.html?scene=tour&m=8970.78&yaw=0&pitch=-4&fov=81&ink=1&phase=7). The lab control **Distant white lines** changes how much paint a pixel sees. At a grazing angle, a thin stripe can drop between the four sample points in the WebGL canvas. On the next frame the same stripe may cover several points, giving a short white flash.

## Method

The approach draws on the distance-filter idea in [Fast Prefiltered Lines, GPU Gems 2](https://developer.nvidia.com/gpugems/gpugems2/part-iii-high-quality-rendering/chapter-22-fast-prefiltered-lines). The implementation uses the game's projected road surface in the local preview and an original box integral for the actual widths. It creates no new strip geometry.

1. Scan the registered V9 paint faces. Match boundary segments against the deck and its dark paved edge. Reject ambiguous or interrupted pairs, junctions and abrupt direction changes. Of 219,594 directed paint boundaries, 156,973 match the deck and 52,482 the dark edge. Most of these edges are parts of a continuous stripe.
2. Fit a signed cross-stripe axis, offset and half-width on a one-metre lattice with sparse 8 by 8 pages. The sign of the last component identifies a paved shoulder. The local table has 58,808 supported positions. It occupies 831,550 compressed bytes and 5,832,704 bytes as an RGBA32F texture. Unit 0 is available on the three road materials.
3. Reconstruct the distance from neighbouring knots after bringing the axes to the same orientation. Decline inconsistent axes, offsets, materials and unsupported cells. Project the pixel's two screen axes into that field. Subtract two integrals of the resulting trapezoidal distribution to get the area between the edges.
4. Keep the ordinary shader on close surfaces through 12 m, at 145 m and beyond, outside the three assigned materials, and where a steep or greatly stretched pixel would make this approximation unreliable. Shade wet paint and wet asphalt separately under the same film before mixing. The reflection pass is assessed separately.

## Evidence

The first geometric check used 12,449 partly covered pixels with local support. Broader coverage testing retained all 1,113,658 partially covered samples at 12–120 m across 903 recorded views, including repeats and potential occlusions. Mean absolute area error against clipped paint triangles was 7.45 percentage points with four samples, 5.79 in the first trial and 5.53 with the second. An independent 16 by 16 union mask gave 7.45, 5.81 and 5.55. Some sharp bends still defeat the model. The test found 231 samples worse by more than ten percentage points and 64,309 better by that margin.

Seven windows of three consecutive driver views were rendered in dry and wet light, with the effect off, on, on and off. Across 679 flagged positions, reversals over 18 brightness levels fell from 424 to 268 dry and 240 to 130 wet. The broader 6,520-position check found 533 to 365 dry and 288 to 169 wet, including four and one new cases. Real occlusions by plants remain in the totals. All 42 controls restored exactly. One repeated wet measurement differed by one green level at a single pixel. Unsupported parts of the line at 9.33 km remain unchanged.

The second trial cost check alternated ABBA and BAAB over six cameras and 36 blocks per weather state. The median GPU change was −0.052 ms dry and +0.079 ms wet. Treat differences this small as machine-specific observations. The measurements do not include a native Rally build. The reflection isolation run found 96.8% of the signed wet brightness shift went away with the screen reflection switch off. A partially covered pixel in the original pass mixed the neighbouring stripe into the resolved road colour a second time.

## Reflections at paint boundaries

The Moving storm preset now enables **Wet marking edges** (`filmEdges=1`) in addition to the dry paint control (`ink=1`). The choices can be changed independently. The first controls how the wet reflection is blended. The second controls estimated paint area. The older gallery links keep their own settings.

A resolved colour sample on a half-painted pixel already contains both the paint and the asphalt. The reflection pass tests depth against just the asphalt samples. Replacing their colour with the resolved pixel counts the white paint twice. Instead the new pass computes the change between the proposed reflection and the original resolved colour. For each RGB channel it finds the opacity required to avoid a negative source contribution, uses the largest required opacity, then adds only the premultiplied change to the samples that passed the test. The blend is exact for a homogeneous destination. The remaining partial-pixel error is measured below. This keeps the road's darkening and the strength of reflected light separate, two cues also distinguished in [Lagarde and Harduin's wet-surface presentation](https://seblagarde.wordpress.com/wp-content/uploads/2013/08/gdce13_lagarde_harduin_light.pdf#page=60).

On 32,541 partly painted samples the mean signed reflection residual dropped from −2.260 to −0.138 display levels, and mean absolute residual from 2.261 to 0.191. With reflection correction alone the 679-position test counted 123 strong wet reversals. With both controls on it counted 69. The legacy wet result was 240. On the wider screen 163 became 106 when paint sampling was added to the corrected reflection. All six reads agreed on which strong flashes remained. Real occlusions and unsupported line sections still contribute.

The correction does incur a local cost. Across 36 interleaved blocks at six cameras with the storm at 10 seconds, median paired GPU time rose by 0.620 ms. The individual 95th percentiles were 4.72 and 5.59 ms. These numbers describe this browser, GPU and camera set only.

The repeated wet reads were not bit-identical. Up to 443 of 542,064 pixels differed by one channel level, with no larger difference on these frames. Rounding the source and turning off dithering did not resolve the discrepancy. Keep raw repeats as a separate test from the visible flashes.

## Reproduce with private inputs

Generate from the exact V9 preview before copying the receipt and its one checked packet to the private viewer. The preview verifies the manifest, scene registration, compressed payload and raw field. Neither the field nor the station images belong in Git.

```powershell
& .work/tools/uv.exe run --offline --frozen python -m integrations.sky_ink
& .work/tools/uv.exe run --offline --frozen python -m integrations.sky_ink --verify
$env:TOUGE_INK_REPLAY='1'
& .work/tools/uv.exe run --offline --frozen pytest tests/test_sky_ink.py -q
$env:TOUGE_INK_REPLAY='site/generated/projects/skyline/growth'
node --test site/sky-ink.test.mjs
Remove-Item Env:TOUGE_INK_REPLAY
```

The road mesh, line locations, traffic rules, contact and collision remain unchanged.

## Repeatability follow-up

The full [route check](SKY_MOTION.md) found small wet repeat differences. Separate browser experiments used 21 fixed wet views in the seven original speed windows. The camera, wetness, road data, coverage model and multisampling stayed fixed. These experiments omitted the later storm ripples and wet grain so their counts apply to the isolated test.

In a reduced seven-camera check, enabling depth writes at equal depth, masking out framebuffer alpha, changing the alpha factors, flushing commands and splitting signed reflection into additive and subtractive draws each left repeat differences. Disabling blending gave exact repeated reads in all 21 views for each of seven replacements. That isolates a contributing path on this machine. It does not establish a driver defect.

| Treatment | Strong reversals among 679 | Among 6,520 | New strong cases among 679 compared with current | Unpainted samples changing by more than eight brightness levels |
| --- | ---: | ---: | ---: | ---: |
| Current blended correction | 69 | 106 | 0 | 0 |
| Unblended replacement | 130 | 169 | 81 | 11 |
| Skip high-contrast bright pixels | 54 | 90 | 5 | 5,797 |
| Skip only the mapped paint band | 122 | 165 | 64 | 295 |
| Combine paint map and contrast | 64 | 101 | 10 | 2,057 |

The last column is relative to the current correction. It screens 4,308,078 samples whose 3 × 3 neighbourhood is entirely on asphalt away from the projected markings. It counts samples across frames. The contrast gate removed reflections from unpainted areas. The paint-only gate missed some flashes. Kept the blended correction and the strict repeat test. The experimental alternatives are private measurements and are absent from the driving presets.

## Combined sun and damp road

[See the July bend at 8,970 m](http://127.0.0.1:8711/growth.html?scene=july&m=8970&yaw=0&pitch=-7&fov=94&phase=14&weather=damp). A custom directional sun previously lit the road using a colour gain while reconstructed paint edges kept the earlier scalar light. Each wet endpoint now receives the exact gain used on its parent surface before atmosphere and wet-film calculations. The ordinary daylight and storm presets use their original lighting paths.

A paired browser run used 14 positions, seven states and a 1,002 × 564 buffer, varying only the lighting correction between runs. Under July light the damp road changed at 6,248 pixels, 4,557 by over eight channel levels. The 6,231 pixels changing by over one level had an average brightness difference from the same camera with paint sampling disabled of −12.68 before and −0.23 afterwards. Mean absolute difference fell from 12.89 to 3.35. The disabled sampler serves as a comparison for colour bias only. Its thin-line coverage still flashes in motion.

The dry and disabled-sampling images matched exactly, as did all 14 restored July images. All 98 sets of plant, tuft, branch, triangle and call counts agreed. Low east changed 6,248 pixels and overhead changed 6,194. The original non-directional damp road had one pixel differ by one level at 8,970 m. This check isolates surface response without screen reflections or falling rain.
