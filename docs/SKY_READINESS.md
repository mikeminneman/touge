# What can carry over from the Skyline preview?

The most consequential missing native proof is the low ground cover. Three original plant models account for 715,672 of the 1,216,033 proposed additions. The archived V3 trial demonstrates a route to placing the other models. Applying a visual effect to the browser's grass, clouds or wet asphalt does not change the game.

This is an offline inventory. It reads local registrations and receipts, projects proposed instances using the viewer's JavaScript on the CPU and writes private reports. It never accesses the game, builds a package, opens an editor, runs a browser or alters the viewer.

## Reproduce the comparison

Run from the checkout with the original private V9 inputs, archived trial and motion reports, pinned builder metadata and Node available. A clean public checkout can run the synthetic tests.

```powershell
uv run --frozen python -m integrations.sky_readiness
uv run --frozen python -m integrations.sky_readiness --camera 483 0 -4 81
uv run --frozen pytest -q tests/test_sky_readiness.py
```

An additional camera takes timed metres, yaw, pitch and horizontal field of view in degrees. Repeat the option for more poses. Set `TOUGE_READINESS_REPLAY=1` to include the registered replay in the tests. The tool prints an immutable report directory under `.work/skyline/lab/readiness/`. Keep that directory, the private source files and all packages out of Git.

| Report | Interpretation |
|---|---|
| `readiness.json` | Input digests, model indices, layer evidence, historical native receipt, weather and browser timings. Unknown game measurements remain null. |
| `sectors.csv` | 272 timed intervals per side, with main, original and optional counts separate. The last interval ends at 13,596.883 m. |
| `cameras.csv` | Left and right driver views at each interval centre, 12 additional views and any requested poses. Counts cover only the strict additions. |

For the 50 m strips, the nearest point on the registered driver guide assigns timed distance and side within 35 m horizontally. Looking forward, left includes an exact centreline tie. A start boundary belongs to the interval starting there. The route endpoint belongs to the last interval. Local coordinates are east, north and up in metres relative to the registered EPSG:6676 survey origin, with the original LAS vertical reference. The script compares all three published grass, shrub and tree histograms with independent counts from the packed buffers.

| Root set | All | In corridor | Outside |
|---|---:|---:|---:|
| 4.201 displayed plants | 26,632 | 25,913 | 719 |
| V9 strict additions | 1,216,033 | 1,132,433 | 83,600 |
| Optional habitat, held separately | 24,459 | 23,683 | 776 |

The outside column includes offsets over 35 m and roots beyond the timed endpoints. An empty strip says nothing about terrain visibility, pavement or planting suitability. Root counts do not measure land cover.

## What has been verified

V9's main field still uses the V7 ticket. The ledger verifies that ticket, its 26 source digests and the optional file independently. It re-encodes every proposal and optional placement, including the seed and cull index, and compares SHA-256 per cell in row order. It also checks the original hedge and mat model order, all three geometry levels and texture chains against the preview. The parent field comes from registered display packets.

The evidence groups below partition the strict additions. The three material columns in the sector table subdivide `preview_mat`. Do not add them again.

| Evidence | Roots | Meaning |
|---|---:|---|
| `same_v3_layer` | 142,308 | Six complete source descriptions agree with V3, including paths, digests, spatial cells and culls. The model counts match the corresponding trial tiers. |
| `model_only` | 349,766 | The model names occurred in V3. The whole layer differs. The original native metadata reader accepts the layer settings. |
| `unused_mat_cull` | 8,287 | Lip and under use supported models and carry an unused mat setting. Omitting that one key in memory leaves every used distance unchanged. |
| `preview_mat` | 715,672 | Skirt, leaf and straw still need a native pipeline and review. The archived writer rejects the top-level mat kit key. |
| `unverified` | 0 | Reserved for unresolved model membership or mixed evidence. |

The original native reader agrees on cell sizes and cull pairs for the 500,361 non-mat additions after that metadata-only comparison. This check produces no replacement ticket. The V9 field as a whole has no native verification. Stock references use proxy shapes in the viewer. Matching a model name establishes no visual equivalence.

The V3 grass03 receipt records 688,310 added instances in 1,474 hierarchical instanced mesh components with 13,773 cluster nodes. The six files totalled 861,188,369 bytes compared with 762,582,542 for 4.201. The recorded maximum position discrepancy of 0.208 mm describes serialization precision only. The ledger follows the archived summaries from the scenery ticket through the rally and detail passes, checking the recorded registry and collision identities from the planted scenery onward, and mesh and event identities from 4.201 to grass03. It reads receipts only. The native count of 26,634 inherited instances includes two non-plant placements. The 31 event instances are recorded separately. See [the original native audit](FOLIAGE_NATIVE.md).

## Where to look

The V9 packed model ID is byte 30 of each 36-byte row. In the 16-float decoded array use `data[i + 13]`. IDs 26, 27 and 28 denote skirt, leaf and straw in that order. They contribute 358,481, 305,428 and 51,763 strict roots. Verify the exact template list before using those indices. For a conservative A/B, retain the full 4.201 parent, toggle only those three templates in the strict additions and disable optional habitat, lab placements and substitutions on both sides. Keep camera and lighting fixed. Any derived shadow or ground tint that still assumes the missing roots should be disabled or recomputed.

The CPU survey uses the live viewer decoder, camera and selection functions with full packet availability at 982 × 552, eye height 1.4 m and lateral offset −1.45 m. Each regular sample looks left or right 31°, pitches down 7° and uses 94° horizontal field of view. Mat detail levels cost 46, 26 and 10 authored triangles per instance. Counts precede occlusion and alpha testing. They exclude secondary passes, dynamic substitutions and all parent foliage.

| Timed viewpoint | Selected strict | Without mats | Mat triangles |
|---|---:|---:|---:|
| 450 m left | 8,888 | 1,802 | 70,908 |
| 475 m left | 8,841 | 1,493 | 96,904 |
| 3,068.5 m straight, −4°, 81° | 16,078 | 10,975 | 73,790 |
| 7,275 m right | 19,093 | 12,409 | 84,460 |
| 11,250 m, −39°, −10°, 81° | 8,200 | 5,114 | 44,584 |
| 13,573.44 m right | 13,841 | 4,354 | 116,022 |

The largest proportional change among the 544 regular samples is 83.11% of selected additions at 475 m left. The sample median is 36.71%. The 450–500 m left strip itself contains 1,789 skirts, 47 hedges and zero parent plants. Cameras also see adjacent intervals and distant hills. Only matched image comparisons can establish visible impact. Unreal can cull or switch detail in clusters, so the browser's individual root selection cannot predict the in-game transitions. [Epic's foliage documentation](https://dev.epicgames.com/documentation/en-us/unreal-engine/foliage-mode-in-unreal-engine?application_version=5.6)

### Matched browser images

**Start at 5,700 or 8,340 m.** In the 14 paired V9 captures, hiding the mats changed 25.62% and 28.85% of those two frames. The slope between shrubs becomes conspicuously bare. At 450 and 475 m looking left, only 0.10% and 0.37% changed despite much larger reductions in selected root count. The foreground buildings obscure much of the bank.

The private comparison is `.work/skyline/lab/readiness/compare.html`. Open it beside the original `gap1` and `gap1r` directories, drag the divider or press A, B or C. The local 3D links use the same camera and `matGap=0` or `matGap=1`. These 1,002 × 564 captures keep the road, surface tint, original plants, phase 7 and still air fixed. Counts include any RGB change, including shadows. All 14 full-view restores matched the first PNG byte for byte. Their submitted root and triangle changes matched the CPU projection at the captured aspect ratio.

The private replay test exercises the gather cache at one unchanged pose key per camera, toggling off, on, on and off. Across 556 poses and 14,584,829 camera and shadow bin memberships, every retained instance buffer and every restored full buffer matched. The test checks that the two Susuki tuft profiles remain available when the other three profiles are hidden.

## Weather and material limits

### Weather donors and version boundaries

Checked 31 December 2026. The Skyline input uses country code JP. Its archived spec (`f4dc2a46…`) sets 35.25714° N, 138.97157° E, UTC+9 on 15 July 2025. These fields set solar location and date. Session weather and time stay under game control. [Sky configuration](https://github.com/icq4ever/ACRMapGenerator/blob/v0.15.1/builder/config/sky.toml)

| Input path | Expected weather donor | Evidence |
|---|---|---|
| [Touge wrapper](../scripts/build-stage.ps1#L295-L297) | Wales, inferred | No `Weather` override. The location template is Alsace, while track and variant use Hafren South. |
| Local ACRMapGenerator 0.13.0 Auto | Greece | JP is absent from this version’s scenery table. Its Mediterranean fallback applies in the separate Python path. [Local version’s rules](https://github.com/icq4ever/ACRMapGenerator/blob/a956e4851bda3d8bf821878a00b4a785a4122e81/src/acr_map_generator/weather.py) |
| [Upstream 0.15.1](https://github.com/icq4ever/ACRMapGenerator/releases/tag/v0.15.1) Auto | Alsace | JP maps to temperate before the latitude fallback. [Scenery table](https://github.com/icq4ever/ACRMapGenerator/blob/v0.15.1/src/acr_map_generator/export/scenery.py), [region rules](https://github.com/icq4ever/ACRMapGenerator/blob/v0.15.1/src/acr_map_generator/weather.py) |

Both builder versions offer Wales, Alsace, Greece, MonteCarlo, Sweden and Livigno. An explicit region checks the track’s weather distribution, optimal air temperature and each variant’s weather configuration against the donor. An absent region skips this comparison. The ledger records the pinned local estimate. No region was switched. [Pinned verifier](https://github.com/icq4ever/ACRMapGenerator/blob/a956e4851bda3d8bf821878a00b4a785a4122e81/builder/tools/acr-additive/Weather.cs), [0.15.1 verifier](https://github.com/icq4ever/ACRMapGenerator/blob/v0.15.1/builder/tools/acr-additive/Weather.cs)

The generator’s separate Test Play option sets initial conditions with a temporary session mod. It warns that the game may substitute unsupported weather. Neither path exposes the [preview storm’s](SKY_FRONT.md) position-dependent timing, runoff or custom graphics. [Session limits](https://github.com/icq4ever/ACRMapGenerator/blob/v0.15.1/builder/docs/play-session.md)

For a future authorized offline test, compare explicit Wales and Alsace with matched dry and wet starts. Check the [asphalt, paint and edge](SKY_ASPHALT.md) together at 5,700 m and compare shelter at both tolls. The fit (`374fcc45…`) rotates the stage 66° and shifts height by −479.45 m while menu elevations stay absolute. Verify sun direction and temperature at two elevations before attributing differences to climate. ACR documents altitude-dependent temperatures and locks conditions in Time Attack and Challenges. [505 Games release notes](https://support.505games.com/hc/en/assetto-corsa-rally/articles/assetto-corsa-rally-0-6-update-steam-6)

### Native display limits

ACR demonstrates changing weather and time on its own stages. Published mod support includes custom liveries, and the developers warn that unofficial packages depend on the engine version. Treat the stage workflow as a private third-party experiment. [ACR 0.7](https://assettocorsa.gg/assetto-corsa-rally-ea-07-out-now/), [ACR 0.6](https://assettocorsa.gg/assetto-corsa-rally-ea-06-out-now/), [developer compatibility notice](https://steamcommunity.com/app/3917090/discussions/0/525387040750189662/)

The [terrain writer](https://github.com/icq4ever/ACRMapGenerator/blob/a956e4851bda3d8bf821878a00b4a785a4122e81/builder/tools/acr-ref/DropIn.GroundMic.cs#L49-L60) sets [wetness porosity](https://github.com/icq4ever/ACRMapGenerator/blob/a956e4851bda3d8bf821878a00b4a785a4122e81/builder/config/visuals.toml#L695-L709) to 0.5 for mixed ground layers 1, 3 and 4 at build time. This tells us nothing about how [Touge’s separate Saverne asphalt](../src/touge/asphalt.py#L10-L32) or lane paint responds to rainfall.

For the existing pipeline, static authored textures and compatible material parameters are the strongest candidates for transferring a look. The moving storm, cloud shading, surface wetness, reflections, autumn transitions and localized atmospheric effects remain WebGL experiments. A material instance changes parameters exposed by its parent. Reproducing these effects would require separate native support and validation. [Epic's material instance documentation](https://dev.epicgames.com/documentation/en-us/unreal-engine/instanced-materials-in-unreal-engine?application_version=5.6)

## Historical browser performance

Each archived trial sampled 72 short clips of seven poses at 72 km/h and ten virtual steps per second, 982 × 552 with four samples. The timing summaries use 404 eligible draws per trial after initial poses and retries are excluded. Each registration passed 1,008 cold repeats, 1,008 settled repeats and 144 checks each for split and settled split views. The full option strings differ between these runs, so the difference cannot be attributed to rain alone.

| Archived trial | CPU median / p95 | GPU median / p95 | Peak triangles | Calls at peak |
|---|---:|---:|---:|---:|
| Tour | 8.00 / 11.90 ms | 6.07 / 9.73 ms | 1,979,666 | 583 |
| Storm | 10.90 / 18.40 ms | 7.19 / 12.11 ms | 2,057,549 | 598 |

Both peaks occurred at 3,068.5 m. These are archived browser measurements with additional lab effects. The ledger makes no FPS forecast and does not combine CPU and GPU times. Reassess with matched poses, controls, settings and frame timing in any future authorized native test.
