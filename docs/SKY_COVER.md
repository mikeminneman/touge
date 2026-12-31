# Where the short grass meets the bank

**Use colour only for the next preview.** The clusters along the right shoulder at 8,968 m look suspended above the bank in the original view. The lower edges are dense and markedly darker than the soil. All four prominent clusters have visible grass within about a millimetre of the terrain in the static replay.

Try [8,968 m right](http://127.0.0.1:8711/growth.html?ref=v9&mode=after&m=8968&yaw=32&pitch=-8&fov=81&cover=1&cardEdges=1&roll=1&feather=2&leaf=1&wetTips=1&sectors=1), [9,750 m right](http://127.0.0.1:8711/growth.html?ref=v9&mode=after&m=9750&yaw=31&pitch=-7&fov=94&cover=1&cardEdges=1&roll=1&feather=2&leaf=1&wetTips=1&sectors=1) and [10,450 m left](http://127.0.0.1:8711/growth.html?ref=v9&mode=after&m=10450&yaw=-31&pitch=-7&fov=94&cover=1&cardEdges=1&roll=1&feather=2&leaf=1&wetTips=1&sectors=1). These links show the viewpoints with the main foliage options. Additional lighting, land and road controls were active in the archived trials. Change `cover=1` to `cover=0` for the original or `cover=2` to include antialiased edges.

## Check the ground first

The private [Roll](SKY_ROLL.md) control contains 141,068 instances of model 0, `touge_susuki_cover`, across the parent and the V7 proposal. The replay transforms all 16 original bottom vertices per instance and samples the registered triangles directly underneath. The lower levels of detail reuse those positions, with 16 and 10 vertices. The vertical test uses local east and north and the original absolute survey height in metres, with the viewer origin restored. It includes support slots 1, 5, 12, 13 and 14. Missing or multiple surfaces separated by more than 1 mm fail the check.

All 2,257,088 samples are below the surface. The closest is 6.10 mm below. The 134,110 positive-seed trial rows in the static fixture have at least 8.85 mm of burial. The remaining rows include parent and held plants. Every one stays in the contact count. These samples check the endpoints at rest. They cannot guarantee every point between them, every wind phase or the shape of live collision.

The first-hit check samples the actual foliage UV coordinates and distinguishes the original cards from the extra rolled blades in each view. The lower 30% of the four texture quadrants has 57–61% coverage at the original visible cutoff. The upper 30% has 1–11%. This difference, combined with heavy shade near the roots, outlines the flat bases.

| View | Region in a 1002 × 564 frame, x / y | Main stem row | Burial, mm | Lowest visible sample, mm |
|---|---|---:|---:|---:|
| 8,968 right | 585–624 / 238–258 | 698263 | 10.93 | 0.67 |
| 8,968 right | 626–669 / 253–274 | 698266 | 10.93 | 0.37 |
| 8,968 right | 765–821 / 285–313 | 698684 | 32.96 | 0.31 |
| 8,968 right | 815–895 / 280–319 | 698274 | 11.05 | 1.04 |

Stem rows are zero-based indices into the private replay array. The first cluster is visible again 3 m later at x744–813. Terrain and original authored plants occlude each other in this check. The cameras use the timed path, driver offset −1.45 m and height 1.4 m. The two close views use yaw +32°, pitch −8° and horizontal FOV 81°. The others use ±31°, −7° and 94°. The 28 m root range and nearest opaque texel omit stock proxies, subsequent sector additions, subpixel coverage, texture filtering and wind. The second 9,750 m pass extends root range to 70 m. Hardware comparisons therefore use approximate model masks.

## Material and comparisons

`site/sky-cover.mjs` exports `coverVertex` and `coverFragment`. The shader uses the existing spare XYZ channels of `featherLocal` where the first fringe pass has set its strength to zero. Only original Cover cards on the proposal layer qualify. Frozen rows and the additional swept blades keep their original appearance. `coverMode` is the sole new uniform. There is no extra sampler, varying, geometry, motion, phase or draw. The shader works across the proposal, including the central and southern slopes. The separate [Meadow](SKY_MEADOW.md) reserves continue to govern its own colour pass.

Mode 1 mixes the lower blade sheaths towards a muted, light-dependent soil tone, keeping texture detail. The blend follows rest height, UVs and the existing instance seed. It ends by 20.5 cm and leaves dark crevices in shadow. It does not sample the ground. Mode 2 adds a reduction in multisample coverage towards the rims. It never increases opacity. Its cap is at least 0.166, above the single-sample visible threshold of 0.155 and the depth threshold of 0.1. The test checks 131,328 pairs of byte opacity and edge strength, plus values immediately either side of each threshold. The renderer disables the entire effect during shadow casts.

In `cover1r` and `cover1l` frames 0, 1 and 2 use daylight and 3, 4 and 5 use low sun, each in the order original, colour, colour plus edges. Frame 6 repeats the daylight original. All 20 repeats are identical at RGB precision. Plant, tuft, triangle and draw counts match across all seven states per pose. The comparison uses 8-bit display luma on the lowest 30% of each card texture within the named region.

| View / left x | Pixels | Day original | Colour | Plus edges | Low original | Colour | Plus edges |
|---|---:|---:|---:|---:|---:|---:|---:|
| 8,968 R / 585 | 78 | 41.4 | 59.6 | 59.8 | 44.1 | 62.4 | 62.8 |
| 8,968 R / 815 | 253 | 45.2 | 61.8 | 61.6 | 47.8 | 64.8 | 64.6 |
| 9,750 R / 779 | 205 | 39.2 | 57.1 | 56.9 | 38.6 | 55.8 | 55.5 |
| 10,000 L / 230 | 32 | 58.6 | 71.6 | 71.7 | 54.7 | 67.8 | 67.9 |
| 10,450 L / 210 | 280 | 37.4 | 53.7 | 53.7 | 29.5 | 40.4 | 40.5 |
| 11,800 R / 845 | 43 | 37.8 | 59.2 | 59.5 | 34.7 | 54.8 | 55.1 |

At 8,968 m, colour alone changes 10,063 of 565,128 pixels. The edge option changes an additional 598 pixels compared with colour alone. At 9,750 m the additional count is 98, and at 10,450 m it is 699. Mode 1 preserves the entire opacity field and gives most of the visible improvement.

For a local contrast check, pair each changed lower-band sample with the nearest unchanged pixel outside the replayed plants, up to six pixels away. This selects edges only. An unchanged neighbour may show another layer. At 8,968 m daylight, the 958 qualifying samples have a mean absolute luma difference of 18.2 before and 10.0 after. At 9,750 m, 524 samples improve from 32.7 to 16.2. At 10,450 m, 3,237 samples improve from 13.3 to 8.3. There is some overshoot in shade. At 10,450 m daylight the signed difference changes from −11.1 to +2.9. Under low sun it stays below the neighbouring value, from −13.5 to −3.0.

The small dark groups at the far side of the 9,750 m turnout include Cover at about 15, 29–30 and 34–37 m. The tiny point at x68–80 is Leaf and Cut. At 10,450 m, Cover explains several dark groups on the slope, while the pale spots at x392–473, y224–262 are Skirt and Leaf with additional blades. Painted lines and broad access holds remain untouched. The repeated flared shape is still visible at 10,000 m. These are static material comparisons only. A still cannot establish whether a clump pops into view during motion.

## Replay locally

Prepare the [Roll inputs](SKY_ROLL.md) and the signed driver path first. The optional paired step requires both sets of seven-state captures. No browser or GPU is required to read the stored comparisons.

```powershell
.work/tools/uv.exe run --frozen python -m integrations.sky_cover_view
.work/tools/uv.exe run --frozen python -m integrations.sky_cover
.work/tools/uv.exe run --frozen python -m integrations.sky_cover --paired
.work/tools/uv.exe run --frozen pytest tests/test_sky_cover.py
node --test site/sky-cover.test.mjs
```

The outputs are private under `.work/skyline/lab/cover`. The ground and atlas report SHA-256 is `2cbe945b4bd7c28e0a2bfd85d55ca21072b1300f801a5646ab3bb520cec95f24`. The paired still report is `0d2487bf8e9d259dde95eb72b0da9f9d27ef8327692bc5e3c3f2464afa13c5d7`. Original survey and vegetation credits carry through from the [audit](GROWTH_AUDIT.md). No game files, source textures or captures are included.
