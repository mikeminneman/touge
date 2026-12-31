# Moving driver review

Use this private check when a still comparison looks convincing but a cut, cull radius or change of foliage detail might be visible while moving. The tool drives two copies of the local growth viewer through identical timed camera poses. It requires the prepared V9 packets, Node, the local Playwright runtime and Chrome with WebGL2. No dashboard server, game or editor is involved. Coordinate access to the GPU before running a capture.

## Run a check

From the project root, use PowerShell. The first command validates the two scenes and prints the intended switches without starting the browser or writing files. Remove `--plan` to capture.

```powershell
node scripts/sky_motion.mjs --name glance --variant 'canopy=1' --at 5700 --frames 5 --plan
node scripts/sky_motion.mjs --name canopy01 --base 'leaf=1&sun=low' --variant 'canopy=1'
node scripts/sky_motion.mjs --name rain01 --base 'sun=low&leaf=1&weather=shower&wind=.4&rain=1&cycle=1' --variant 'wetTips=1&feather=2' --phase 15 --advance
node scripts/sky_motion.mjs --name bend01 --section D --base 'sun=overhead&broad=1' --candidate 'sun=overhead&edge=1' --frames 21
node scripts/sky_motion.mjs --name route01 --base 'scene=v9' --candidate 'scene=daylight' --preset route --frames 7 --fps 10 --advance
node --test site/sky-motion-model.test.mjs
```

Each run gets a new folder under `.work/skyline/lab/motion/<name>/`. Open `index.html` locally. It uses small JPEGs of the centre and most affected adjacent pair, up to six images per clip. Amber boxes locate the tile of greatest temporal change after accounting for control motion. Compare the same column vertically to check the treatment and successive columns horizontally for movement. `frames.csv` contains every measurement. `report.json` adds the run plan, camera projections, timing samples, packet identities, browser version and per-image hashes. The tool keeps full-resolution pixels in memory only. Keep captures local.

## Scene and camera controls

- Use `--base` for common options and exactly one of `--variant` or `--candidate`. The variant overlays changed switches. The candidate supplies an independent complete query. Both start with the registered after view, air, tree proxies, woods, surface, paving and ridge. Always quote ampersands in PowerShell. `--variant 'mode=after'` repeats the same scene for a negative control.
- The tool uses the active local renderer and two independent browser pages in sequence. It validates the effective switch values against the viewer and prints changed fields, including implied options such as `understory` when using `wetTips`. Camera, comparison, animation and diagnostic switches belong to the harness. Unknown or conflicting switches fail. The current viewer has separate controls for wind strength and phase. Supply wind in the query and phase on the command line.
- A scene name in `--base` or `--candidate` expands through the same local registry as the driver preview. Append explicit settings to override it, for example `--candidate 'scene=shower&canopy=1' --phase 14`. The receipt stores all expanded switches. Use `--variant` for incremental changes to an existing scene. Select only the scene changes you want to measure.
- Quick mode uses 4,800, 5,700, 11,250 and 3,430 timed metres. Use `--preset survey` for 17 representative cameras in all six sections including the 950 and 6,410 m cuts, Fuji opening, Minami turns and final ridge. `--section A` through `F` select one group. `--at 8340,11742` selects explicit stations. These are samples, so distant features may merit a second pass with `--yaw -31 --pitch -7`.
- Use `--preset route` for 72 distributed clips in driving order. Each twelfth of each section has one clip. A reviewed station wins over the interval midpoint when available, retaining all 17 survey centres. Combine with `--section D` to narrow this to 12 clips. The tool reports progress every 12 clips and compresses temporary measurements in memory. The spaces between clips remain unsampled.
- Driver eye height is 1.4 m, offset −1.45 m, horizontal FOV 81°, yaw 0°, pitch −4°. The camera follows the route at the actual local grade. The viewport targets a 982 pixel drawing width. The report records actual dimensions. `--speed 72 --fps 30 --frames 9` gives 0.667 m spacing, with the centre frame at the named station. The sample frequency sets virtual spacing independently of actual GPU speed. Use 5–41 odd frames and at most 80 clips, limited to 720 camera pairs for clips of 5–9 frames or 360 for longer samples. Use 21 or more frames at these defaults to include a possible 12 m streaming refresh. Avoid an interval straddling a stage endpoint.
- The default phase is fixed at zero. `--phase 15 --advance` puts the middle frame at 15 s and moves wind, rain and weather by one sample interval before wrapping at 64 s. Each clip restarts from its planned phase. Rain gets the driving flag for the motion exposure.
- Use `--debug` only to shorten a setup check. This disables repeated-frame verification. The active split is still checked. It cannot be combined with `--settled`.

## Diagnose first-draw differences

Run the same short clips with `--settled` to compare two untimed renders at every pose after the first timed render. For a route replay, preserve the original scene names, clip centres, sample spacing, phase and motion options.

```powershell
node scripts/sky_motion.mjs --name settled01 --base 'scene=v9' --candidate 'scene=daylight' --at 5170.833333333333,5362.5,7268.75,7456.25 --frames 7 --fps 10 --advance --settled
```

The first fully loaded measured draw A supplies the contact sheet, timing and motion measurements. Its camera may have been visited during streaming. B and C redraw immediately at the same camera and phase with timing disabled. The receipt checks every RGBA byte and each digest in both A→B (`verification.cold`) and B→C (`verification.settled`). At clip centres it also checks the right half of the split independently against A and B. With identical scenes it compares the corresponding B and C hashes across pages. Any discrepancy fails the run, including an isolated difference in A that disappears in B and C.

Compare `unstable_pixels` and `settled_pixels` in the CSV. A zero in the latter alongside a nonzero first count means the two untimed draws agreed. It does not identify the cause of the initial difference. The CSV also gives the coordinates and maximum channel difference from B→C. Retain both results when reporting a run.

## What the numbers mean

All motion measurements use the same camera basis, ENU eye position, guide station, focal ratios and active core terrain and planting tiles on both sides. The loopback server from the static comparator authenticates requests and verifies the registered manifests and content-addressed assets. It fingerprints allowed local studies and disallows changes to a shared resource during the comparison. Both sides use the same code snapshot. The first pose of each clip settles before measurement. Any later pending or blocked draw is discarded and retried at the same position. Unresolved streaming, a missing layer, a GL error or a changed registration aborts the run.

At each pose the default pass redraws the scene and compares all RGBA pixels. At each clip centre it checks the actual half-width V9 split against the full reference endpoint and full candidate on **that same page**. The V9 split reference is the viewer's own reference for the loaded settings. The separately configured `--base` page can contain its own experiments. An unequal repeated frame, split mismatch or unequal digest between identical settings leaves a flagged receipt and a nonzero exit code. A comparison limited to lighting or material also fails if plant, detail-level or vegetation-layer counts change unexpectedly.

If a repeat differs, open the affected clip's control or trial result in `report.json`. Compare the independently computed `rawSha` and `repeatSha`. The `forensics` record includes the first affected pixel in top-left reading order, its WebGL row, both RGBA values, the worst pixel, maximum channel delta and a third same-pose read. It also reports per-draw camera, streaming version, origin, cache activity and plant counts. `thirdVsInitial` and `thirdVsRepeat` distinguish a transient from a persistent difference. A recovered third draw still fails the repeat check, including a single one-level difference. All WebGL reads finish before any thumbnail processing. The JPEG always uses the original pixels. The CSV includes the first coordinates and third-read counts for filtering.

Temporal analysis averages display luma in 2 × 2 pixel footprints. At each step it measures the mean absolute change, fraction changing by at least 16 levels and reversal energy. Reversal energy counts the smaller amplitude of consecutive changes of opposite sign at each location. The same measurements run on the signed candidate-minus-control image. This separates common camera movement from a change contributed by the treatment. A steady tint offset produces zero residual motion. A local jump is assigned to a 16 × 9 grid cell, indexed from the upper left, by subtracting that cell's median step from its current mean. More than eight extra levels raises a review flag.

Global flags compare steps within a clip to its median plus the largest of six median absolute deviations, 35% of the median and a small absolute floor. The floors are 1 luma level for each full view, 0.5 for the residual, 0.65 and 0.3 for the corresponding reversals, 0.06° for the change in the camera forward step, and 80 for summed absolute LOD count changes. LOD counters track submitted instances per level. Swapping two instances may leave these totals unchanged. A tile change, crest or sharp bend can produce real image motion, so outliers require visual review. This comparison cannot prove that a particular asset popped or that no defects exist elsewhere.

CPU timing measures draw submission including any synchronous waits inside the renderer. GPU time uses the WebGL disjoint timer extension when it returns a complete valid set. A blank value means unavailable. Readback, repeat verification, split checks, JPEG encoding and reporting are outside the timed call. First poses and packet retries are excluded from aggregate timing. The serialized readbacks, cache state and separated runs make these approximate draw costs. Gameplay frame rate and real driving smoothness require separate observation.

## Camera-only heading study

The optional `dampHeading(path, m, pose, length)` takes a raw driver camera before frustum construction. It rotates all three axes together about local up. A symmetric cosine average of the route heading reaches 3 m ahead and behind and contracts at the endpoints. The correction is capped at one degree. A stopped inspection, a seek and a moving view use the same heading at a given timed station. The eye, vertical look angle and recorded road points remain unchanged. Keep the same heading mode on both pages. Assess the camera itself with separate runs.

The private CPU test checks the approved path digest and compares 40,791 poses spaced one third of a metre apart. At 72 km/h the 30 Hz sample gave a 95th percentile absolute second difference in heading of 0.214° before and 0.175° after. The peak fell from 0.752° to 0.501°. This measures the camera path. Judge the feel of a corner in motion before selecting a default.

```powershell
$env:TOUGE_DAMPING_REPLAY='1'
node --test site/sky-damping.test.mjs
```

## Comparing longer visibility

When a scene extends the draw distance of a selected tree, compare its added submissions against the exact original row and fade at that eye position. The first checker treated a changed count as a placement mismatch. The revised checker reconstructs expected far crowns from their packet and compares that delta independently of actual submitted counts. A camera move can change the visible subset even though all roots stay fixed.

The 135-pose return replay matched all predicted counts. The 330 entries and exits across 126 steps all had the culled crown beyond the frame boundary. The original geometry and the added crowns both moved across the screen quickly at 4,445 m. Check very thin skyline detail at full size as well as in thumbnails.

The first Ridge drive comparison with Daylight covered 20 locations, 11 moving frames each, both scenes. All 440 first and 440 settled repeats and both sets of 40 split checks passed. Median GPU time rose from 5.19 to 6.58 ms in this headless browser sample. The two 95th percentiles were 9.55 and 10.4 ms. These figures exclude initial loading and cannot predict game frame time.

## 31 December matched drives

The route check sampled 72 centres at seven successive frames each. It compared V9 with Ridge drive and, separately, with Moving storm. Each run included 504 camera positions for each side, a second and third read at each position, and both split comparisons at each centre. A new sunrise or afternoon preset needs its own check. This is sparse temporal evidence between the 544 fixed shoulder frames.

| Pass | First repeat mismatches | Settled mismatches | Split mismatches, first and settled | Median GPU time, V9 to trial |
| --- | ---: | ---: | ---: | ---: |
| Ridge drive | 0 / 1,008 | 0 / 1,008 | 0 and 0 of 144 | 4.70 to 6.75 ms |
| Moving storm | 396 / 1,008 | 411 / 1,008 | 37 and 39 of 144 | 4.74 to 7.62 ms |

All the storm differences were on the trial side. None exceeded one 8-bit level. The largest first repeat difference covered 694 pixels. The largest settled difference covered 731. All 883 failed comparisons are retained in the private storm-final receipt. Its command exits nonzero by design. The two 95th percentile trial times were 10.01 and 11.39 ms. These are warm timed draws on this machine. Stream, startup and game costs are separate.

The independent raised-target replay with the same daylight settings found all 1,116 in-view targets through 40 m and 526 beyond 40 through 55 m preserved, with zero losses or gains at both 982 × 552 and 2,150 × 1,209. These checks do not certify collision or visibility in weather.

## July afternoon and low eastern sun

The additional run compares Low east to [July at 16:30 JST](SKY_JULY.md). It follows the current terrain at 90 km/h and 30 frames per second with the weather clock advancing. The 16 centres span 70 to 13,546 timed metres. Each has 11 poses. This samples travel around those points only.

All 352 full-frame and 32 split checks matched initially and after settling. The 176 pairs shared their plant, distance-group and cell counts. Differences in submitted triangles in 19 pairs followed shadow-map redraws. Low east alone refreshed in 14, July alone in five. For that reason the measured GPU medians of 6.63 and 4.90 ms cannot be interpreted as the cost of changing the sun.

Of 160 successive steps, 68 triggered at least one local review flag. The largest three occurred near 8,966.67, 3,967.50 and 551.67 m. Motion was stronger on the Low east side of the saved miniatures at all three. Neither a jump nor a reversal was unique to July. The common jump at 996.67 m coincided with a 1.13° turn of the camera in one step. The switch at 3,432.5 m changed 123 distance assignments in both views. An independent calculation of direct cloud attenuation found a maximum July step of 0.00076. Inspect the bends at normal speed before deciding whether to enable camera smoothing. Shadow and distant shape changes can still be visible between sampled positions.

```powershell
node scripts/sky_motion.mjs --name july-drive --base 'scene=sunset' --candidate 'scene=july' --at 70,330,550,810,1000,3430,3970,4400,4800,6840,7497,8970,9331,11450,11940,13546 --frames 11 --fps 30 --speed 90 --phase 7 --advance --settled
```

### Smoother turns

Repeat the July command with a fresh name and the two inputs `'scene=sunset&damped=1'` and `'scene=july&damped=1'`. [Try the same bend near 7.5 km](http://127.0.0.1:8711/growth.html?scene=july&m=7480&speed=90&damped=1&phase=7). Toggle **Smooth camera turns** to compare.

All recorded eye coordinates matched their originals. The greatest correction to the heading was 0.329°. Peak absolute second difference in heading decreased in all 16 clips. Across the 144 three-frame windows, the maximum fell from 0.421° to 0.336° and the 95th percentile from 0.237° to 0.234°. At the 7,497 m bend the peak fell from 0.421° to 0.306°.

The 352 full frames and 32 split checks again repeated exactly on both passes. Camera curvature flags fell from three to one. The shared jump near 997 m remained and the comparison between lighting treatments had another jump flag one frame later. Both runs retained 68 local effect flags. The improvement in the sharpest turns supports keeping smoothing available. It remains optional for matching recorded bearings.
