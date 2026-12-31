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
