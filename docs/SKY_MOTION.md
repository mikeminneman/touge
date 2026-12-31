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
