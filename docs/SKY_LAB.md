# Reviewing the Skyline from the driver's seat

Open **Milestone 4 → Both shoulders** on the private workboard. Each of 272 intervals has an independent left and right observation. The top strip follows the left shoulder. The bottom follows the right. Select a point or use the arrow keys. Drag the wipe, or use Show trial, Show V9 and Split view. Each view links to a matching 3D camera and the ground coverage atlas.

## What was compared

The control is the V9 planting on both roads. The first experiment changes light through leaves, the sun angle, distant hills, lake ripples and the lower shape of bamboo. Both use the same roots. They exclude the optional Minami thickets. A change in this comparison cannot by itself identify which of those treatments helped.

The camera sits 1.4 m above the road, 1.45 m from centre on the driver's side. Both bearings use a 94° field of view with 7° downward pitch. The recorded eye positions are every 50 timed metres from 0 to 13,550. The final interval ends at 13,596.883 m. A camera can see features in a neighbouring interval. This is a visual inspection at fixed angles. It cannot cover every hidden slope.

The six reviewers recorded a finding and an action for all 544 views. The first pass flags 79 as high priority and another 141 for checking. Flags cover visual defects and holds that need preserving. They are not 220 instructions to plant. In particular, the 1,350 m left wall, distant sky gaps at 2,550 and 4,600 m right and buried cables at 13,150 m left need separate investigation.

The bars beside each photo use the main proposal's ground data from the same timed bin and side. They show how many visible ground samples have no plant envelope in reach. A zero does not mean leaves fill every pixel. Try the atlas's second and third measures to see gaps inside those envelopes.

## Replay with private data

Start with the locally verified V9 display, survey and QA inputs. See [the comparison guide](SKY_COMPARE.md) for the Node and Chrome setup. Keep the frozen sweep for regressions. The command refuses to overwrite an existing directory. A fresh review can use a different short label.

```powershell
& .work/tools/uv.exe run --offline --frozen python -m scripts.sky_lab all
node scripts/sky_compare.mjs --preflight
node scripts/sky_sweep.mjs sweep
& .work/tools/uv.exe run --offline --frozen python -m scripts.sky_review
```

The sweep produces 1,088 local JPEGs and a report under `.work/skyline/lab/sweep`. Each `sectors/{a,b,c,d,e,f}/review.json` under the lab directory is optional and must cover its entire section once provided. Each row has `m`, `side`, `kind`, `priority`, `note` and `action`. The publisher rejects mismatched cameras, placement counts, stale images, repeated addresses and partial reviews. It updates the private index after checking both images for each row. Regenerating after a scene change requires a new comparison and an independent review of affected notes.

## Which switches to use

* **V9** keeps the same root records on both halves. **Detailed** compares against the older scene. Select **Candidate** for timing a single scene.
* [Sun angle](SKY_SHADOW.md), [wind](SKY_WIND.md) and leaf lighting operate independently. Copy view records the clock and opens the link paused. The [July afternoon](SKY_JULY.md) direction uses the project date and location. The other light settings remain illustrative.
* The [staggered bamboo](SKY_BAMBOO.md) changes 51,530 profiles when the optional layer is included. It retains 829 original shapes at sightline-sensitive locations. The final road and raised target comparisons match the control at both tested widths. The thicket option still has its own pre-existing longer-range holds.
* The [ground trial](SKY_VERGE.md) leaves the Nagao hollow and approach untreated. Much more texture is visible at Hakone. The small grass blade experiment only draws on existing near mats. Its first pass is subtle, with substantial near geometry cost.
* [Hills and lake](SKY_DISTANCE.md) separate the ridges and add a wind pattern to the water. [Summer clouds](SKY_CLOUD.md) use one baked field with three illumination channels. Across seven camera positions and three sun settings the lower half of every frame was unchanged by the cloud switch.
* Ten combined views matched separate control and candidate draws pixel for pixel on both sides of a 41% split, including the older Detailed comparison. This is a local WebGL result. Game materials, lighting and performance still need a separate native evaluation.

All lab switches default off. The application does not rewrite the signed placement files, road, collision or manual overrides. Keep all generated images, plant data, survey inputs and game references private.


## Recheck both shoulders

The six reviewers worked in timed metres. Each owner checked both shoulders and a shared boundary. Follow the separate guides for [Nagao and Hakone](SECTOR_A.md), [the northern woods](SECTOR_B.md), [Shakushi](SECTOR_C.md), [the middle pullouts](SECTOR_D.md), [Lake View](SECTOR_E.md) and [the southern ridge](SECTOR_F.md) to reproduce the evidence before joining it. The fifth study ends at 11,300 m. The last uses a surface response with no new roots.

| Section | Timed start | New plants |
| --- | ---: | ---: |
| A | 0 | 721 |
| B | 2,200 | 1,363 |
| C | 4,500 | 1,865 |
| D | 6,800 | 4,469 |
| E | 9,050 | 5,403 |
| F | 11,300 | 0 |

For [the driving presets](SKY_SCENES.md), prepare the local optional materials and geometric studies first. The trials publisher reads the existing private registrations and rejects a stale parent. Once the local sources have been prepared, run the following from the checkout. Choose unused sweep folder names and pass the same names to the publisher. The first sweep uses the existing V9 study and the lab lighting. Each follow-up captures a fresh control at each camera and varies one feature.

```powershell
& .work/tools/uv.exe run --offline --frozen python -m scripts.sky_sectors
& .work/tools/uv.exe run --offline --frozen python -m scripts.sky_trials all
node scripts/sky_sweep.mjs horizon01 horizon
node scripts/sky_sweep.mjs sections03 sectors
& .work/tools/uv.exe run --offline --frozen python -m scripts.sky_review --horizon horizon01 --sectors sections03
```

The join rechecks source hashes, section ownership, model, role, unique IDs and the packed pivot positions against all V9 groups, including optional thickets. The nearest older root was 0.289 m away. The minimum between additions was 0.367 m. The 13,821 records travel as a separate static overlay. The original V9 plants and their warnings are retained. The density graph and decision dots describe the earlier placement work.

[Planting](http://127.0.0.1:8711/sky-review.html?pass=sectors#450-L) submitted extras at 387 of the 544 cameras. 350 JPEG pairs differed. At 982 × 552, the median pair had only 34 pixels with an absolute difference of at least 12 in one channel. 85 pairs had over 1,000 such pixels. Compression, shadows and occlusion affect this diagnostic. It measures visible change, not improvement or area covered. The row of isolated shrubs on the ridge at 450 m needs more work. The six original raised-target checks retained all 1,114 visible targets through 40 m at widths of 982 and 2,150 pixels in both the strict and optional studies. This sample does not certify visibility throughout every bend.

[Distant terrain](http://127.0.0.1:8711/sky-review.html?pass=horizon#4600-R) submits more ground at 175 cameras. 83 views change. This closes the large sky wedges, but small openings remain at 4,000 and 4,550 m on the right. The peak additional draw is 535,449 triangles. Keep the [first streaming trial](SKY_HORIZON.md) optional.

The [weather study](SKY_WEATHER.md) is a separate comparison. Switch to dry before judging sightlines. The bank experiments operate on existing mixed ground and grass, with protected areas around the start, both stations, the layby, finish and stop. Where the terrain is steep, soil and leaf shading can reach areas excluded from actual planting. The masks confer no new permission to place plants.
