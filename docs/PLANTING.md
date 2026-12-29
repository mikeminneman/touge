# Roadside planting on the connected Skyline

## Two banks on the full route

[Ashinoko bank](http://127.0.0.1:8711/trackside.html?v=v1&take=ash&split=.24) · [Reverse view](http://127.0.0.1:8711/trackside.html?v=v1&take=reverse) · [Nagao start](http://127.0.0.1:8711/trackside.html?v=v1&take=start&split=.24) · [Fuji](http://127.0.0.1:8711/trackside.html?v=v1&take=north) · [Shakushi holdout](http://127.0.0.1:8711/trackside.html?v=v1&take=check&split=0)

Choose **After** and ride uphill. At 5,537 m the low clumps interrupt a smooth bank on the left. Their forms still look isolated, especially above the lower cut at 5,597 m. On the other side of the route the start gains a higher canopy. Both comparisons keep Build 14's registered surface, camera and light. The right side uses the Build 15 plan. The browser approximates foliage with original artwork. The 13.997 km review distance starts on the approach. Planting windows use timed metres from the start gate.

The corridor pass covers both Skyline roads wherever suitable evidence and clearance coincide. Two additional left banks use repeated lower laser returns under the crowns. At Nagao 71 sites passed in the first 120 timed metres. On Ashinoko 61 passed at 5,280–5,400 m. Each stood clear of the gutter, apron, posts, cables, buildings, island, fixture footprints and added forest. The candidate rejected 39 other plants on the four-corner test. Root checks do not model the full moving grass mesh. Inspect the upper and lower edges on steep terrain.

| Build 14 trial | Low references | Added trees | Added nominal LOD0 triangles | Local plan bytes |
| --- | ---: | ---: | ---: | ---: |
| Existing placements | 0 | 0 | 0 | 0 |
| Lean | 1,416 | 9 | 78,573 | 103,766 |
| Mixed | 4,799 | 9 | 288,833 | 344,560 |

**Keep Lean for review.** Both keep all 132 bank sites. Mixed spends 210,260 more nominal triangles elsewhere. The comparable Build 11 to 12 package change for 1,390 low plants and nine extra trees was 730,448,038 to 730,641,574 bytes, an increase of 189 KiB. Merged triangles remained at 2,894,450. Plans, packages, network transfers and runtime allocations have different costs.

**Build 15 readback.** The six package files grew from 733,546,229 to 733,743,301 bytes (+197,072 bytes, about 0.188 MiB). All 1,416 low references survived in three new components using 194,199 bytes, with zero copied plant asset bytes. Nine extra trees share an existing component. Both packages have 2,911,774 merged triangles, 39 sections and byte-identical collision. The nominal decor total rose from 8,392,308 to 8,470,881 triangles. No game performance inference follows.

An independent expanded-cylinder test used the 1.32 m centreline camera with a 25 cm allowance in radius and height. All 69,959 interpolated guide intervals cleared the summit for these added plants, with a conservative minimum vertical margin of 35 mm. This covers one camera path and one target. Existing obstructions, wind and different cameras still matter. Plant roots use the displayed ground. At timed 49.135 m that ground differs from collision by 0.245 m. The four-corner screen misses 9.6 mm of excess drop at timed 5,661.488 m and 1.3 mm of excess rise at 7,631.277 m in a conservative full-box stress test. Inspect these sites and the three new roots around 6,613–6,616 m in motion.

Use a frozen unplanted Refined preview, its matched survey and routes, the same coverage cloud, and the two local ground and upper-return clouds. Substitute local paths for the variables. The cloud inputs use the project's survey frame and retain the source heights. Never replace a published review directory.

```powershell
uv run --frozen python integrations/visual_planting.py $manifest $preview $survey $plans --routes $routes --target "20674.4279348394" "-70886.67185253251" 3776 --cloud $wide --upper-cloud $nagao --bank 0 120 left $nagao --bank 5280 5400 left $ashinoko --stable-sites --check-feet --side left --stand -10 40 --cap 12 --tall --dual
uv run --frozen python integrations/trackside_study.py $manifest $preview $survey $plans $destination --previous $earlierPreview
```

Omit `--previous` if there is no older forest in the identical terrain frame. The [crest](http://127.0.0.1:8711/trackside.html?v=v1&take=crest) and [return](http://127.0.0.1:8711/trackside.html?v=v1&take=edge&split=0) swap only the grove. Both keep the proposed planting. The lower edge is still visible around 405 m reverse. See [the forest study](DISTANT_FOREST.md).

The selected plan file digest is `495ab1e0e4c4a736a0e28b5dd968eb44ee3184a22da62a06fa17adcc15299b00`. The site identity option uses local east, north and template to keep rotation stable when distant runs change. Comparing the Build 13 and 14 trials, all 1,413 unchanged sites kept their yaw even as the cable list changed. Three new sites passed near timed 6,610 m. The new key changes legacy rotations once. Keep both options off to reproduce the old recipe. Generate a fresh plan for every new registration.

## Earlier single-bank comparison

[Start bank](http://127.0.0.1:8711/fuji.html?view=12&plants=3&compare=cover&split=.22) · [Under the trees](http://127.0.0.1:8711/fuji.html?view=13&plants=3&compare=cover&split=0) · [Exit](http://127.0.0.1:8711/fuji.html?view=14&plants=3&compare=cover&split=.4) · [South toll](http://127.0.0.1:8711/fuji.html?view=9&plants=3&compare=cover&split=.5)

**Keep the Lean native plan for a controlled drive.** Switch between Existing trees and Build 10 sites. Both halves keep the Build 9 road and illumination. The comparison approximates the stationary bonnet camera at the start with a 75° horizontal lens and 0.965 m eye height. Ride moves along the road. The browser draws original proxies at the intended positions. Scattered and Full pockets show a much larger pool of proposals before fitting game references. Their silhouettes and costs cannot represent the packaged options.

## Scope of 4.VQ.013

The low-cover pass runs across both roads, 13.997 km including approaches. It leaves unsupported stretches open. A separate, more detailed crop supports 71 additional clumps in the first 120 timed metres on the left. In the −10 to +40 m interval at offsets 5–18 m left, 551 of 647 observed square metres contain upper returns at least 4 m high and 608 contain repeated lower returns. Fitting nine additional crowns increases estimated coverage of the upper cells from 29 to 105. The hollow remains open. These are proposed positions under measured canopy. The data does not identify the individual species or trunks. All 3,986 original peak records survive.

* Select proposals from observed low returns and eligible vegetation zones. Respect the manual exclusions, openings, service area, gates, paved surfaces, fixtures, posts, cable and building eaves. Reserve 1.5 m beyond the eaves and 0.35 m around optional fixture footprints in addition to each plant radius. Keep uncertain gate and access areas open. Re-evaluate after any layout change.
* Fit only collision-free, uniformly scaled and yawed native meshes. HighGrass, GrassTall and Willow reuse existing game materials by reference. The extra tree crowns use the existing SilverBirch11 reference. Recheck the prepared surfaces after fitting. Use conservative envelopes for the sightline checks. The nine crowns are separated by at least 6.5 m from original peaks, including skipped ones.
* In the Build 10 study, minimum low-plant margins after radius were 0.642 m to pavement, 0.227 m to cable, 2.976 m to eaves, 1.367 m to markers and 9.34 m to the apron. Testing the full reported height above the pivot plus 5 mm and a 25 cm radial expansion found no new blocked summit rays in 16,797 sampled road positions. The bounding boxes are coarse. Check feet, wind, leaf contact and projecting branches in motion. Some outer box corners extend over sloping ground.
* The 40–70 m service ring lacked sufficient undisturbed support and access clearance. A 160–240 m holdout accepted 43 clumps and a 4,240–4,340 m holdout accepted 35. Both stayed out of this package. The latter left the median forward visible count at two. Even at the start, where the estimated visible count with proxy crowns rose from four to 42 at timed zero, seven of the first 24 eyes still saw no low clumps. Evidence and visibility both matter.

## Measured cost and tradeoffs

| Checked stage | Package bytes | Merged display triangles | HISM components incl. gates | Nominal decor LOD0 triangles |
| --- | ---: | ---: | ---: | ---: |
| Build 9, Lean relief | 727,136,851 | 2,864,917 | 12 | 8,392,308 |
| Build 10, Refined and planted | 727,635,905 | 2,869,927 | 15 | 8,471,247 |

The six packaged files grew by 499,054 bytes or 0.476 MiB in total. Refined accounts for the additional 5,010 merged triangles. Collision stayed byte-identical, with 4,746,359 triangles. The 1,389 low references use 190,527 component bytes. They are split into 754 HighGrass at 27 triangles, 297 GrassTall at 97 and 338 Willow at 54. Reported fade is 100–150 m on these three groups. No matching fade guarantee exists for the trees. The extra nine trees cost 11,520 nominal triangles in an existing component. No new cooked plant texture was added. Actual GPU cost, game load time, VRAM and network download size remain unknown.

| Native proposal | Low plants | Added trees | Nominal additional LOD0 triangles | Local plan bytes |
| --- | ---: | ---: | ---: | ---: |
| No plan | 0 | 0 | 0 | 0 |
| Lean | 1,389 | 9 | 78,939 | 98,976 |
| Mixed | 4,937 | 9 | 300,485 | 338,911 |

Mixed remains a planning alternative. It needs a clear gain from the moving camera before spending the extra triangles. For Lean, the report accounts for every reference, with zero copies and no dropped items. The maximum translation discrepancy on readback was 4.85 mm. This is a structural check, separate from in-game draw distance, placement and driveability.

## WebGL motion check

Use Run timing on the [local study](http://127.0.0.1:8711/fuji.html?view=12&plants=3&compare=cover&split=0). RTX 3080 Laptop, ANGLE Direct3D 11, multisampling, 1280 × 720, 80° horizontal. Four windows start at 246 m forward, 5,985 m reverse, 3,650 m forward and 12,635 m reverse. Each moves 1 m per frame, warms for 14 frames and records 70 intervals. Three passes rotate the order. The two shadow depth buffers add approximately 18 MiB. The entire local comparison bundle is 131,545,234 bytes, including multiple versions. Estimated buffers and textures are 200.3 MiB. One warm page load took 2,024 ms. A controlled cold load was unavailable.

| Browser rendering, shadows on | Median ms | p95 ms, three runs | Peak ms, three runs |
| --- | ---: | --- | --- |
| Existing | 16.7 | 16.8 / 16.8 / 16.8 | 17.7 / 17.4 / 18.4 |
| Scattered | 16.7 | 16.8 / 16.8 / 16.8 | 17.8 / 17.2 / 19.4 |
| Full pockets | 16.7 | 16.8 / 16.8 / 16.8 | 17.3 / 18.1 / 18.5 |
| Build 10 sites | 16.7 | 16.8 / 16.8 / 16.8 | 17.9 / 17.7 / 17.7 |

The peak Build 10 interval occurred at 12,632 m. No interval exceeded 50 ms. With shadows off the same Build 10 p95 stayed at 16.8 ms across all passes. Display pacing limits the comparison. There is no measured speed advantage.

## Replay from an unplanted control

First prepare the private [matching inputs and preview](FUJI.md#reproduce-offline). Set `$wide` to the wider apron crop and `$upper` to the Nagao cloud, with their metadata alongside. Set `$routes` to the matching route directory. The survey must include the original observations database and its corresponding cloud, mesh, road, scenery and override data. Preserve the acquisition metadata and timestamps. The recipe uses absolute E, N, elevation in metres, EPSG:6676 with the original survey height reference. Plant proposals are local ENU. The adapter converts them to IR X, Y, Z in east, up, south order. Section limits are timed metres in the forward direction, independent of the road guide axis.

```powershell
& $uv run --frozen python integrations/visual_planting.py $manifest "$work/preview" $survey "$work/plans" --routes $routes --target "20674.4279348394" "-70886.67185253251" 3776 --cloud $wide --upper-cloud $upper --upper-start 0 --upper-end 120 --side left --stand -10 40 --cap 12 --allow-refined "$work/relief" --tall --dual
Get-FileHash -LiteralPath "$work/plans/lean.json"
```

On the frozen Build 9 preview the 13 outputs repeated byte for byte. The Lean SHA-256 is `ab9d23c56b875fe30792b47eaaf3139eb7ef95469049fc4d4dfc1f29e838b662`. The prepared Build 10 stage digest starts with `bc0660e4`. A new preview or survey produces its own plan. Do not transplant an old plan. Omit `--allow-refined` for an already Refined control. Omit `--dual` for only the Lean native plan. Use a new output directory each time.

The engineering adapter accepts the checked `lean.json` as `--plant-plan` in a subsequent preparation from the same inputs. Omit that option for rollback. Never place a second copy of a proposal layer over the native result. The plan generator does no packaging. Compare the post-build reference counts, prepared identity, collision, cover, clearance, size and materials before scheduling a drive.

**Drive check when authorized** · Hold weather, vehicle, resolution and camera fixed. Compare the crest, hollow and feet at the start, the left cable at 1,431 m midpoint, the Fuji glimpse and occlusion at 3,675–3,725 m, the two toll approaches and the 12,632 m reverse window. Reject foliage crossing lane edges, controls, mirrors or the summit, hard popping at 100–150 m, conspicuous root gaps or repeated hitches. Record full frame intervals over three matching runs.

Survey © 静岡県 VIRTUAL SHIZUOKA FY2019 via AIGID, CC BY 4.0. Vegetation zones derived from 現存植生図2024 (環境省生物多様性センター), PDL 1.0. Water © OpenStreetMap contributors, ODbL. Contains modified Copernicus Sentinel data 2023. See [licences and sources](../DATA_SOURCES.md). No game art, survey archive or driving footage belongs in these sources.
