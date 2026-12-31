# Skyline hillside vegetation · local preview

Use **Compact** with the seven-clump Minami group and the 80 distant crowns on top of the three V4 hillside layers. This is an offline study against Skyline Detailed 4.201. The viewer team owns display and the lead owns the board and build. No new assets, package, collision, road, installed scenery or game measurements are part of this pass.

The local **V5 comparison** includes all six hashes among the team's 1,068,570 proposal rows. Drag the divider at [Upper Bank](http://127.0.0.1:8711/growth.html?m=330&yaw=24&pitch=-6&mode=split&trees=1&air=1), [Fuji](http://127.0.0.1:8711/growth.html?m=3430&yaw=33&pitch=2&mode=split&trees=1&air=1), [Ashi](http://127.0.0.1:8711/growth.html?m=11940&yaw=-66&pitch=0&mode=split&trees=1&air=1) or the [south station](http://127.0.0.1:8711/growth.html?m=12670&yaw=0&pitch=-3&mode=split&trees=1&air=1). The local viewer follows the latest team proposal. These links use timed distance. Field records below use guide distance.

## What goes into the viewer

Each folder under `.work/skyline/growth-hills/` supplies an additive UTF-8 `balanced.jsonl` with one array per line. V4 already contains the first three. Keep the earlier V4 files in place and add only the last three. Remove those three to return to V4.

| Folder | Instances | Purpose | SHA-256 prefix |
|---|---:|---|---|
| root | 21,828 | First stands, 5° summit reserve | `33733505e94c` |
| extra | 11,895 | Preserve the actual upper mountain in the outer part of that reserve | `fc428d035273` |
| wings | 1,217 | Outer banks at three protected approaches, whole envelope beyond 40 m | `b9deda3993a4` |
| compact | 9,756 | Interlocking crowns in existing stands with a clear projection | `3ef8f8b1a4ef` |
| south | 7 | Left bank beyond the south station, 32–35 m to guide | `c14922142935` |
| far | 80 | Observed upper tree groups 180–350 m from the guide | `125286df8e70` |

Full hashes are in `integrations/growth_hills_verify.py` and the private `combined.json`. The first three also have `lean.jsonl` alternatives totalling 16,651, each a subset of its matching balanced file. Choose one tier per layer. The compact trial uses the balanced parents. Omit the intermediate `close`, `pruned` and `sky` studies.

Each row carries ID, template, position, quaternion XYZW, three scales, horizontal sweep, top, layer and role. Stage IR uses local east, absolute survey elevation, local south in metres. The survey uses EPSG:6676 east and north with unadjusted LAS heights. Frame `a4d5ebe7fbf8424ccc68` and actual visual mesh `6eca761091ce…` are pinned. A yaw-only stock reference is a shape choice. The inferred stem and species are unconfirmed.

## What changed on screen

The three additions cost 9,843 references and 1,669,326 raw JSONL bytes. Their summed highest and last LOD triangle counts are 13,880,090 and 131,710. For all six the corresponding counts are 57,881,497 and 671,295. Actual visible work depends on fades, overdraw and cluster selection. [Epic’s foliage guidance](https://dev.epicgames.com/documentation/unreal-engine/foliage-mode-in-unreal-engine) explains why a group may change LOD together. Measure the runtime separately.

The 31,590-placement dense study lost one rounded candidate to the upper-mountain check. Sampling every 24 timed metres plus 17 fixed poses retained 9,773 of the accepted placements. The newer V4 ground cover excluded 17 more. At the fixed cameras, Compact retained 15,276 of 15,336 projected changed pixels and 355 of 372 changed sky columns summed across the views.

| Pose | Additional foreground pixels | Columns gaining foliage over sky |
|---|---:|---:|
| 2 · Upper bank | 4,316 | 91 |
| 3 · Toll approach | 1,529 | 59 |
| 4 · Rock cut | 959 | 76 |
| 9 · Mikuni | 2,397 | 5 |
| 13 · Lake opening | 2,960 | 26 |

These counts isolate Compact. The seven southern clumps add 2,267 pixels in pose 14. Far adds 209 pixels and 11 sky columns in pose 13. Gains at 5, 6 and 15 are slight or absent. The CPU estimate uses 640 × 360, the V3 stock baseline, original viewer crown triangles, B43 terrain, opaque cards and approximate fades. It excludes non-stock low cards, holes in the leaf alpha, lighting, wind and native LOD behaviour. Existing foreground foliage can also be replaced in the projection. No sampled change covered water at these angles.

Readback of all 44,783 rows found 32,039 trees, 136 occupied 100 m guide bins and 5,798 additions at guide 11–13 km. Minimum new-tree stem distance was 2.828 m. The nearest static envelope stayed 30.500 m or more from every guide segment. Maximum pivot error after the intended sink was under 0.001 mm against the registered triangles. This checks centre contact only. It says nothing about survey accuracy or animated feet.

All six deltas replayed byte-for-byte. The 28 focused Python tests and 84 local dashboard, growth, Fuji and lake tests passed. In V5 the other team's new grove companions interlock with 16 of the last three layers' horizontal envelopes. The closest centres are 3.54 m apart. One earlier grove pair near `hill-44247-87237` is at 4.00 m versus 4.10 m under Compact's spacing rule. Check its crown silhouette during review.

## Replay and transfer

From the project root, use the locked Python environment, Node and approved local controls. These commands rebuild into **fresh subfolders**. Downstream stages read hash-checked canonical parents, so check the replay against the existing parent before promoting anything.

```powershell
$env:PYTHONPATH = ".;src;.work/acr/ACRMapGenerator/src"
$env:OPENBLAS_NUM_THREADS = "1"
$env:OMP_NUM_THREADS = "1"
$homeHills = ".work/skyline/growth-hills"
function Invoke-HillStudy { & .work/tools/uv.exe run --offline --frozen --no-sync python -B -m @args }
Invoke-HillStudy integrations.growth_hills --output "$homeHills/repeat"
Invoke-HillStudy integrations.growth_hills_extra --output "$homeHills/repeat-extra"
Invoke-HillStudy integrations.growth_hills_extra --outer --output "$homeHills/repeat-wings"
Invoke-HillStudy integrations.growth_hills_close "$homeHills/repeat-close"
Invoke-HillStudy integrations.growth_hills_focus south "$homeHills/repeat-south"
Invoke-HillStudy integrations.growth_hills_route "$homeHills/repeat-pruned"
Invoke-HillStudy integrations.growth_hills_route --far "$homeHills/repeat-far"
Invoke-HillStudy integrations.growth_hills_route --compact "$homeHills/repeat-compact"
Invoke-HillStudy integrations.growth_hills_verify "$homeHills/repeat-union.json"
Invoke-HillStudy integrations.growth_hills_depth "$homeHills/repeat-depth" "$homeHills/compact/balanced.jsonl" "$homeHills/south/balanced.jsonl" "$homeHills/far/balanced.jsonl"
Invoke-HillStudy integrations.growth_hills_ashi
Invoke-HillStudy pytest -q -p no:cacheprovider tests/test_growth_hills.py tests/test_growth_hills_preview.py
```

1. For another road, register its guide, origin, contact surfaces, portal holds, private controls, model bounds, camera list and protected views first. The Skyline hashes, station windows, climate classes and westward Fuji projection are local. Never transplant them by distance alone.
2. Read the 71 registered 1 m census sheets with a six-cell neighbour margin. The optional `integrations.growth_hills_returns` reads the original archives to populate missing `strata` caches. Require multiple ground and vegetation returns per owned cell. Keep the third-highest supported scrub return below 4 m and use local maxima for canopy. Keep holes and incompatible habitat classes empty. The area beyond the historical clip needs dense direct evidence. Preserve differences between stands, exposed scrub and openings, following the approach to distinct regions in [Playground Games’ environment breakdown](https://news.xbox.com/en-us/2021/07/26/exploring-the-biomes-and-seasons-of-forza-horizon-5/).
3. Fit stock bounds and heights to each observed cell. Use density, crown relief and deterministic world-space variation to rank competing candidates, informed by [Epic’s procedural foliage controls](https://dev.epicgames.com/documentation/unreal-engine/open-world-tools-property-reference-in-unreal-engine?application_version=5.9). Check contact against the actual visible surface and limit disagreement with the class-2 fit to 0.70 m for trees and 0.30 m for lower cover. Exclude civil geometry, human uses, V5 holds, prior vegetation and the water. Allow controlled interlocking only among the hillside crowns.
4. Protect 69,960 centreline eyes to Kengamine, the upper relief including every face touching 3,200 m and the 93 replay controls. The continuous source boxes extend 2.6 m horizontally per axis and 1.15 m vertically around the guide eye. Check the 30,116 open lake rays plus 29 and 504 left-view controls with 0.25 m added to the static envelopes. Repeat on serialized positions. Lower Fuji foothills and arbitrary free cameras are outside this proof.
5. Review the change in both directions and in motion before spending more. At Ashi the far slopes across the water sample the regional atlas at roughly 15–21 m per east texel. Test muted, world-anchored stand contrast on a registered woodland mask separately from near cover. The final ridge also contains a different foreground shelf about 350–400 m away.

## Attribution

出典：静岡県 VIRTUAL SHIZUOKA（静岡県3次元点群データ）. Touge processed the [FY2019 laser survey via AIGID](https://registry.opendata.aws/virtual_shizuoka/) under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Touge also processed 現存植生図2024（環境省生物多様性センター）, with historical observations from 2002 and 2004. © OpenStreetMap contributors, ODbL. The registered vista contains modified Copernicus Sentinel data 2023 and terrain via Mapzen. See [project credits](../DATA_SOURCES.md) for the GSI summit, coverage, source terms and processing. All survey, footage, reference asset dimensions, bounds, placements, comparisons and receipts stay private.
