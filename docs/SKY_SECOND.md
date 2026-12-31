# Blending the returning hillside near 7,500 m

[Look right at 7,500 m](http://127.0.0.1:8711/growth.html?scene=tour&mode=after&phase=7&stand=1&second=1&m=7500&yaw=31&pitch=-7&fov=94) and toggle **Blend the middle hillside** with the camera fixed. Then [look left at 8,650 m](http://127.0.0.1:8711/growth.html?scene=tour&mode=after&phase=7&stand=1&second=1&m=8650&yaw=-31&pitch=-7&fov=94). The first camera looks past the near trees to the opposite road. The second looks back into the same wooded slopes. Keep [Wooded slopes at 4 km](SKY_STAND.md) fixed when comparing. This optional local WebGL treatment affects terrain colour only.

## Selecting a return

The 544 timed shoulder views sample the 13.597 km timed section in 50 m steps, with headings ±31°, pitch −7°, eye 1.4 m and lateral −1.45 m. The archived pair at each position includes the original V9 scene and the earlier lab lighting. The earlier set contains gaps repaired in the current horizon. Treat those gaps as separate geometry issues.

A terrain projection at 327 × 184 gives the surface, depth and location of each potential sample. Require adjacent ground (1 or 12) and regional land (38) within 3.5% of the nearer range. Each row below counts ground-side pixels that pass the support tests. A repeated contrast means the ground is warmer by more than one level in red minus blue in **both** area-filtered JPEGs. This low threshold detects candidate boundaries after JPEG chroma filtering. It is unsuitable for grading the result. Use lossless matched frames at display resolution for that.

| Timed interval in m | Cameras | Supported boundary pixels | Repeated contrast | First view by combined score |
|---|---:|---:|---:|---|
| 0–1,200 | 48 | 285 | 82 | 150 R |
| 1,200–2,900 | 68 | 547 | 231 | 1,450 R |
| 2,900–3,850 | 38 | 105 | 32 | 3,450 R |
| 3,850–6,200 | 94 | 4 | 1 | 5,400 R |
| 6,200–7,400 | 48 | 0 | 0 | No matching boundary |
| 7,400–9,150 | 70 | 1,272 | 520 | 7,500 R |
| 9,150–11,000 | 74 | 365 | 151 | 10,450 R |
| 11,000–finish | 104 | 773 | 217 | 11,550 L |

Screening also gives weight to apparently bare high cover where existing tree envelopes have less than half their fade weight. The envelope estimate samples the 4 m cell centre. It cannot predict every alpha-tested leaf or foreground obstruction. The 3,450 m Fuji flank and 10,450 m lake flank score high for bare-looking terrain but have no matching boundary in those specific views. Keep their existing treatments. The 7,400–9,150 m interval has 27 views with at least 20 supported crossing pixels. Its concentration is strongest even after dividing by the number of cameras.

## Spatial support and cost

Every output texel covers 4 × 4 m. A high cell contains at least three airborne returns from 4 m up to, but excluding, 45 m above the local survey ground. Require at least eight valid surveyed square metres and at least six with high returns, covering at least half the valid samples. Require positive vegetation evidence at all four Sentinel samples and preserve complete bilinear clearance to the guide, water, mapped land uses and registered holds. These tests indicate high cover, with no inference about species. The artwork uses the original woodland kernel, height variation, lateral light and distance fade. No planting, heightfield or collision changes.

Across eligible cells with over 0.35 sampled support at 7,500 R, 33,304 of 33,596 valid one-metre samples had high returns. At 8,650 L the count was 23,976 of 24,242. Their median cell heights were 8.1 and 12.6 m. The final selection uses 28 local 64 m squares with at least six measured boundary samples seen from three or more distinct stations. A taper avoids painting the whole map.

| Full weight / zero weight from each square centre | Active texels | Compressed bytes | Strong samples over 0.35 support | Effective covered screen samples in the target interval |
|---|---:|---:|---:|---:|
| 36 / 100 m | 17,549 | 34,418 | 506 | 31,431 |
| **60 / 170 m** | **32,344** | **60,663** | **508** | **43,668** |
| 95 / 225 m | 42,599 | 78,071 | 508 | 53,271 |
| Entire survey-qualified rectangle | 63,212 | 89,290 | 508 | 67,934 |

The middle choice reaches the same number of high-contrast boundary pixels as the two broader options while treating less of the natural slope. The smallest trial loses 28% of the adjacent weighted support, creating a greater risk of a visible thin band. Effective coverage sums interpolated mask weights before foreground occlusion and atmospheric fade. Local east and north are measured from the registered Skyline origin, row zero south. The lower corner is (832, −6,704) m. The 288 × 384 RG8 texture costs 221,184 resident bytes. Keep level zero, clamped linear filtering, no row flip. Both pages use the same 4 m world lattice. The second page ends 336 m south of the original. No eligible centre lies outside the 170 m limit. Bilinear interpolation can extend support by up to one texel per axis. Hold the whole filter footprint at least 9 m from the guide and clear of the mapped exclusions. Limit shading to ranges greater than 255 m and less than 2,600 m, with a smooth rise to 365 m and fade from 1,910 m. Retain the original survey height reference and mesh.

The preview temporarily uses texture unit 11 on ground 1/12 only and unit 5 on regional terrain 38 only. Restore the woodland atlas and straw before any other use, including the far-terrain pass and when leaving the draw. The existing Lake Ashi mask is sampled only by regional material 38. There is no additional texture unit, geometry or shadow operation. Browser timings are separate from game performance.

## Matched WebGL review

**Keep the second study alongside the original stand.** The biggest improvement is on the upper slope beyond the road. In the right views at 7,500 and 7,550 m the diagonal colour break fades into shaded woodland. In the left view at 8,650 m, the abrupt brown crest now reads as part of the same hillside. The road edges and genuine gaps remain distinct. The 10,100 m bend sees the same landscape from the other side with a small change.

The lead captured an initial, treatment and reset PNG at each camera with the Ridge drive preset and the first stand enabled. All 16 resets were pixel-identical and all counts matched across each triple, including calls, triangles, plants and branches. The first stand at 4,400 m, the Fuji control, the 11,691 m approach and the two lake presets were unchanged. The 11 other images changed in 143,631 pixels combined. No graphics timing was recorded for this comparison.

The upper boundary sample includes all adjacent ground and regional pixels within 1,100–2,250 m with depth difference below 3.5% of the nearer point. The colour step is the median difference in red minus blue across those pairs in 8-bit display levels. A dash indicates no pairs at that range. Changed pixel counts cover the complete frame.

| Camera | Changed pixels | Change of ≥5 luma levels | Upper pairs | Upper colour step |
|---|---:|---:|---:|---:|
| 7,500 R | 19,797 | 7,335 | 261 | 14 → 3 |
| 7,550 R | 17,446 | 8,062 | 221 | 13 → 2 |
| 7,750 R | 27,912 | 17,065 | 107 | 13 → 2 |
| 7,900 R | 3,474 | 1,073 | 192 | 2 → 1 |
| 8,450 R | 19,681 | 8,486 | 114 | 10 → 1 |
| 8,450 L | 12,535 | 5,765 | 85 | 10 → 1 |
| 8,500 R | 13,191 | 4,777 | 77 | 10 → 1 |
| 8,650 L | 13,429 | 5,625 | 36 | 11 → 2 |
| 8,850 L | 9,838 | 4,012 | 0 | – |
| 10,100 R | 3,499 | 550 | 0 | – |
| 10,100 L | 2,829 | 321 | 0 | – |

The terrain projection approximates the repaired return using original triangles at longer range. Pixel centres differ slightly from multisample edges. Across the upper two thirds of these captures, 23 changed pixels lay more than two pixels outside the projected treatment, each differing by at most six channel levels. At 7,750 m, 175 further changed pixels were below the review band. A full-height check placed 163 on the intended regional hillside. Twelve mixed edge pixels lay directly beside it along the foreground road silhouette, with channel changes of at most five. The shader excludes the road surface.

### Remaining blue patch

At 8,650 m left, inspect image x 315–390, y 223–275. The cool triangle below the tree line coincides with the one at 8,450 m right, x 248–285, y 185–205. The screen sample requires blue to exceed red by more than eight levels and green by at least one. All 2,369 and 562 such pixels hit regional terrain, at median ranges 455 and 641 m. Their overlap is near local (1,386, −6,025) m, within sheet 08MF9131. The current 71-sheet field has no valid height support there, including at the edge of the cache. The mask correctly remains zero. Keep it separate pending an independently registered height source. Do not extrapolate adjoining trees or apply a uniform tint.

## Reproduction

Run the focused tests from the project root. Synthetic checks exercise projection, missing support, invalid depth, altered frame and texture records, bounds, the shader and the independent checkbox without private assets. Two additional Python checks run when their respective local study files are present.

```sh
uv run --frozen pytest -q tests/test_sky_stand.py tests/test_sky_second.py tests/test_sky_second_rank.py
node --test site/sky-stand.test.mjs site/sky-second.test.mjs
```

To reproduce the selection, use the registered local Skyline terrain, original and proposed viewer packets, the paired drive01 survey, the pinned airborne sheets and the vegetation and exclusion layers described in [the first study](SKY_STAND.md). The first command checks cached inputs when available. The second recalculates the airborne support and all projections from the registered inputs. The last command independently accumulates airborne cells and writes a separate local packet and receipt. It refuses conflicting outputs. It makes no changes to the driving stage.

```sh
uv run --frozen python -m integrations.sky_second_rank
uv run --frozen python -m integrations.sky_second_rank --fresh
uv run --frozen python -m integrations.sky_second
```

The fresh and cached searches produced identical rankings, projected geometry digests and 28 selected centres. Repeating the texture generation recovered the same 60,663-byte packet.

For another road, register its own origin, timed camera pairs, survey and protected features before running the selection. Adapt the sampling windows to local valleys. Derive the centre list from the new projections and evaluate multiple taper widths, including a holdout from the reverse direction. Compare the results on the current terrain and review any views outside the nominated interval where the same physical hill returns. Never transplant these Skyline coordinates or labels.

Contains modified Copernicus Sentinel data 2023, 17 May 2023. 出典：静岡県 VIRTUAL SHIZUOKA（静岡県3次元点群データ）を加工して作成。 FY2019 survey via AIGID, CC BY 4.0. Water and mapped exclusions © OpenStreetMap contributors, ODbL. Terrain via Mapzen. See [project credits](../DATA_SOURCES.md).
