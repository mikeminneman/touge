# Checking sudden changes in roadside trees

The viewer selects tree detail by three-dimensional distance from the camera to each root. The near model is used below 65 m, the middle model below 172 m, and the distant model beyond that. An equality uses the more distant tier. These distances are distinct from the driver's timed station along the stage.

**The clearest regression is the pine at timed 329.868 m.** In the narrow left part of the image, Trim nearly doubled the number of pixels changing by at least 32 display values across a 4 mm camera movement. Keep the original rendering of this single tree available for comparison. The other two close-range stress cases improved. The distant results depend on the measure, so the additional intermediate models remain an experiment.

## Separating camera motion from a detail switch

The private `motion/trimroll` recording covers ten 25-frame clips at 1 m steps. Phase is fixed, wind is off and Roll is active on both sides. The only changes are the canopy, fine canopy and Trim switches. All 500 first and settled repeat checks passed and all 20 paired split checks passed. Each transition preserves the recorded projection and streaming identity across the two variants.

The `motion/settled01` route survey covers 72 seven-frame clips at 2 m steps. It advances phase and changes 33 viewer settings. Neither recorded side enables Trim. The replay borrows these projections to extend the sample of roads, lighting-independent sightlines and camera angles. Two initial trial repeats differed, at 85.667 and 5,356.5 m. All 1,008 settled repeats and 144 settled split checks passed. The recorded differences in that sweep cannot be attributed to Trim.

A bright edge moving across the picture can have a large temporal difference even when its shape is unchanged. For example, at 5,755 m the marked image block contains trees at a median projected depth of 15.02 m. Reprojecting those surfaces to the previous camera gives 48.05 pixels of median motion per metre. The estimated displacement at 103–105 m is 32 pixels per metre. The replay found **no pixel changing tree ownership in the peak block** from a detail switch at 103–105, 3,432, 4,811–4,812, 5,753–5,757 or 7,139–7,140 m in Trimroll. Some of these views have real switches in other parts of the image.

The CPU replay decodes the original placement records and checks the 951 held roots. It reproduces the original exposed branch counts for every Trimroll frame. For each step it freezes the current camera, draws the current terrain and unchanged trees into a common depth buffer, then compares two copies. Only eligible trees visible in both frames that crossed a detail boundary receive their previous or current level. Camera entry, departure and new streaming work are excluded. Camera history resets at every clip.

A pixel **changes owner** when the visible tree identity changes, including between two different trees. A **background toggle** counts only a change between a tree and terrain or sky. Each pixel belongs to at most one threshold. Where two trees crossing different thresholds compete, the previous owner's threshold takes precedence. This affected zero Trimroll pixels and 28 baseline and 26 Trim pixels in the additional projection set.

| Projection set | Tier | Root crossings | Owner changes, baseline → Trim | Background toggles, baseline → Trim | Peak owner changes in one step |
| --- | --- | ---: | ---: | ---: | ---: |
| Trimroll, 240 steps | 65 m | 405 | 35,883 → 26,260 | 18,481 → 11,221 | 2,097 → 1,704 |
| Trimroll, 240 steps | 172 m | 845 | 1,627 → 1,848 | 639 → 844 | 254 → 235 |
| Extra 432 steps | 65 m | 1,145 | 62,449 → 48,164 | 30,603 → 19,501 | 2,914 → 2,226 |
| Extra 432 steps | 172 m | 2,267 | 12,455 → 12,371 | 5,067 → 4,140 | 584 → 663 |

This is a CPU approximation of silhouettes. It retains signed roots through 270 m, local terrain and structures through 265 m, an estimated texture mip and a nearest alpha threshold of 86/255. It excludes grass, shrubs, wind, light, multisampling and faces crossing the eye plane. Terrain slots are treated as opaque. The original detailed foliage study explains the [model and atlas tradeoffs](SKY_CANOPY.md). Unchanged ownership does not imply identical shading or identical material samples.

## Direct browser evidence

Six deliberately difficult crossings use undamped 982 × 552 daylight captures. Positions were solved by bisection against the original root and path. The registered left image is 2 mm before each crossing, the right image 2 mm after. Each pair uses yaw 0°, pitch −4°, horizontal FOV 81°, eye height 1.4 m and lateral −1.45 m. Image coordinates run from the upper left. The numbered bounds in `sky_transition.SPOTS` enclose the union of projected switch differences in both CPU treatments at alpha thresholds 64, 86, 128 and 180, padded by three pixels and clipped to the image. A separate 12-pixel rim estimates neighbouring motion.

The table counts pixels where **at least one 8-bit RGB channel** changed by the stated amount. The luma columns report the mean absolute change in weighted display values, using Rec. 709 channel weights. They are neither linear-light energy nor a visibility threshold. Inspect the original PNG pairs before interpreting any number as a defect.

| Timed station | Tree ID | Distance | RGB ≥16, base → Trim | RGB ≥32, base → Trim | Luma in box | Luma in rim |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 329.8680837 | 13147 | 65 m | 907 → 1,670 | 416 → 815 | 4.64 → 7.43 | 0.33 → 0.48 |
| 3416.7577996 | 440 | 65 m | 2,227 → 2,069 | 966 → 660 | 6.35 → 5.40 | 0.48 → 0.61 |
| 13535.5581796 | 3400 | 65 m | 2,316 → 1,960 | 1,307 → 844 | 10.03 → 8.63 | 0.15 → 0.14 |
| 8629.7790097 | 41995 | 172 m | 121 → 49 | 21 → 5 | 3.68 → 1.72 | 1.42 → 1.40 |
| 11942.4093882 | 50492 | 172 m | 242 → 209 | 67 → 87 | 3.80 → 2.90 | 0.32 → 0.23 |
| 11944.3074351 | 50535 | 172 m | 144 → 147 | 31 → 35 | 2.40 → 1.78 | 0.62 → 0.32 |

The final two distant views improve in mean luma and worsen at the higher RGB threshold. Each comes from a small region near the screen edge. The marker at 8,629 m has elevated surrounding motion. These six screens are targeted stress cases, with residual camera movement and possible effects from other objects. They cannot establish a route-wide rate of visible pops.

## One exposed pine

The 329 m region covers x = 0–73 and y = 59–185. The pine belongs to proposal packet `0762acabe86e64fd14685ffb0055e768deb817642c5d798a3ace953becdbe373.bin`, row 14 counting from zero. The root is model 16, shape 20. Its foliage overlaps a bright opening and other trees. The comparison between two full canopy treatments includes the surrounding tree changes.

An additional CPU check kept the surrounding Trim trees in both variants and switched only this pine to the original model at all three levels. It sampled four eye offset and height combinations in both directions, looking straight and 24° to each side. Of 24 potential 65 m views, 16 were inside the viewing volume. At each tested alpha threshold the single-tree fallback reduced background toggles in 14 views, tied in two and increased none. At 86/255 the total fell from 5,193 to 1,425. The reverse crossing is near 404.5819 m looking backward. At 172 m the fallback depended strongly on the alpha cutoff. Also check 221.2061 m forward. This is a candidate for visual review, separate from manual placement and all existing canopy protections.

### Browser check of the single-tree fallback

The private `switch2` capture repeated all six crossings with only root 13147 using the original canopy at all three levels. The local test substituted one module for the Trim renderer during capture. Its registration check examined 52,761 roots and found exactly three changed shape choices, all for this pine. The pre-existing `switch1` PNGs and proposal packet were left untouched.

| Change across the 4 mm step in the 9,398-pixel box | Original canopy throughout | Trim throughout | Trim with this pine held |
| --- | ---: | ---: | ---: |
| RGB ≥16 | 907 | 1,670 | 640 |
| RGB ≥32 | 416 | 815 | 252 |
| Luma ≥16 | 592 | 1,306 | 410 |
| Mean absolute luma | 4.64 | 7.43 | 3.33 |
| Mean absolute luma in rim | 0.33 | 0.48 | 0.48 |

The hold reduced the high-contrast count by **69% against Trim** at this camera. All twelve baseline images and the ten Trim images at other crossings were byte-identical between studies. In the two affected Trim images, all RGB differences were inside the registered box. The layer and level counts were identical. The branch count fell by one on each side. Submitted triangles changed by +78 before and −126 after the crossing.

Comparing the hold with the all-original canopy also changes the surrounding trees. The numbers include the neighbouring foliage and small camera motion. The result supports a narrowly pinned exception. Keep the reverse and distant checks open until they have matching hardware captures.

## Distant alternative held for review

Trim already shares its first 12 branch cards between middle and far trees, or 14 on pines. The middle tier has 19 more. A private CPU sensitivity run tested five ways to subdivide that transition. One option keeps the existing trunk handoff and draws the first 6 extra cards below 172 m, 13 below 170 m, then all 19 below 168 m. A single subset draws at a time. It uses existing vertices and UVs.

On the same 672 steps, isolating only distant switches, peak owner changes fell from 663 to 517, the 95th percentile from 113 to 99 and the largest single-root change from 293 to 156. But 277 steps had a change instead of 216, total background toggles rose from 4,985 to 5,094, and extra render batches would be needed. The shorter steps could look more active. This remains a sensitivity test on the same views with no independent screen confirmation. No additional distant models are enabled.

## Reproduce privately

The original V9 preview and registered canopy study, private capture directories `switch1`, `motion/trimroll` and `motion/settled01`, Node and the existing .NET 10 SDK are needed for the complete replay. The first command only needs the registered PNGs and matching report. The synthetic tests use no captures. Run from the checkout using the committed environment.

```powershell
uv run --frozen python -m integrations.sky_transition
uv run --frozen python -m integrations.sky_transition --study switch2 --pin e4862c454bb3705b10654ebc13e7bd1c62a6ebc869abb5044e9532333bf21fb9
$env:OPENBLAS_NUM_THREADS = '1'
$env:OMP_NUM_THREADS = '1'
uv run --frozen python -m integrations.sky_transition_motion replay01
uv run --frozen pytest -q tests/test_sky_transition.py tests/test_sky_canopy.py
```

The PNG tool verifies all 24 filenames, bytes, camera positions and paired LOD counts. Its signature includes `report.json`. Use `--output <name>` for a fresh JSON file. The motion replay checks the original report digests and packed geometry and camera buffers before executing two CPU workers. It writes a new private directory under `.work/skyline/lab/motion/diagnosis/`. Inspect `screen.json` for individual steps, clip identity, the strongest block, projected depth, estimated camera displacement and largest affected root. The value −1 indicates that there was no visible tree in the selected block.

The second command needs the separate signed `switch2` directory. Its private caller substitutes `motion/diagnosis/pine/override/pine.mjs` for `sky-canopy-trim.mjs` on this page only. The comparison used the same six poses and URL settings.

For a local recapture the exact caller query was

```text
mode=after&ref=v9&fields=1&woods=1&paving=1&width=982&clouds=1&water=1&distance=1&leaf=1&edge=1&bank=1&shelf=1&sectors=1&cutface=1&grain=1&foliage=1&tips=1&flank=1&hakone=1&verge=1&crest=1&round=1&small=1&asphalt=1&aggregate=1&tufts=1&fineTufts=1&understory=1&wetTips=1&phase=7&feather=2&roll=1&litter=1&litterFine=1&relief=1&reliefFine=1&soil=1&radiance=1
```

The capture caller froze daylight with no wind. At each pose it drew base first, then enabled canopy, fine canopy and Trim together. The report separately records position, triangle counts, LOD counts and branch counts. It does not contain a full settings log. Keep the private captures, source atlas and derived buffers outside Git. No test here certifies the game renderer.
