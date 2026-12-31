# Layered hills and Lake Ashi

Two independent WebGL preview switches on the local [final ridge](http://127.0.0.1:8711/growth.html?m=13540&yaw=-50&pitch=-2&mode=split&ref=v9&trees=1&air=1&woods=1&fields=1&paving=1&distance=1&water=1&split=26). Drag the divider left to reveal the treatment. Both sides use the same plant set. Try [water alone](http://127.0.0.1:8711/growth.html?m=11940&yaw=-66&pitch=0&mode=split&ref=v9&trees=1&air=1&woods=1&fields=1&paving=1&water=1&split=36), [Fuji](http://127.0.0.1:8711/growth.html?m=3430&yaw=33&pitch=2&mode=split&ref=v9&trees=1&air=1&woods=1&fields=1&paving=1&distance=1) and [Mikuni](http://127.0.0.1:8711/growth.html?m=6840&yaw=20&pitch=-4&mode=split&ref=v9&trees=1&air=1&woods=1&fields=1&paving=1&distance=1&split=78). The links follow the team's current preview. Timed metres differ from guide metres.

**Recommendation** — Keep both for local review. Fuji has more separation from the sky and the far side of the lake reads as several slopes. A smooth near bank still shows on the right of Fuji. The closer peninsula and some pale shoreline ribbons need a separate surface investigation. No game, placement, road, collision, package or source imagery changed.

## Visual direction and evidence

Playground's designers describe how they distinguish elevations and frame several landscapes in one long view. That suggested a useful test for Skyline. The darker hillside, far ridges and high peak should stay legible together through a bend. [Official Xbox developer conversation](https://news.xbox.com/en-us/podcast/forza-horizon-6-devs-custom-garages-exploring-tokyo-and-a-giant-robot-official-xbox-podcast/) · [Forza Horizon 6 designer tour](https://news.xbox.com/en-us/2026/05/18/forza-horizon-6-japan-landmarks-launch-xbox/)

I used altitude and path length as separate controls for aerial perspective. The method here is an artistic approximation in display RGB. For physical scattering and real-time aerial perspective see [Hillaire, EGSR 2020](https://diglib.eg.org/items/8a3e5350-18b3-46bd-9274-3add5af88c75) and [Epic's Sky Atmosphere](https://dev.epicgames.com/documentation/en-us/unreal-engine/sky-atmosphere-component-in-unreal-engine). Filtering small waves and separating transmitted colour from reflected light were informed by [Mark Finch, GPU Gems](https://developer.nvidia.com/gpugems/gpugems/part-i-natural-effects/chapter-1-effective-water-simulation-physical-models) and [Epic's single layer water model](https://dev.epicgames.com/documentation/unreal-engine/single-layer-water-shading-model-in-unreal-engine). All shader work is original. No assets or code from other games enter Touge.

The existing [Ashinoko Skyline 02](https://commons.wikimedia.org/wiki/File:Ashinoko_Skyline_02.jpg) panorama by Σ64, 12 September 2012, [CC BY 3.0](https://creativecommons.org/licenses/by/3.0/), moves from green foreground (61,71,57) to slate woods (77,90,102) and blue-grey across the water (135,149,173). The [36:44 autumn drive](https://www.youtube.com/watch?v=CvvTgq8tEio&t=2204s) by Japan Riding, Food and Sightseeing, [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/), also separates a dark verge from cool distant mountains (150,166,194). The five stills remain private. These are median RGB samples from local originals. Camera, date, bearing and exposure differ. The drive's Minami registration remains approximate. Treat the direction of the change as useful, and do not fit an absolute colour target from either photograph. Retain the earlier [lake evidence and Deep Blue choice](CUTBANK_LAKE.md).

## Registered comparison

The lead captured six 1,002 × 564 views with four states each in the private `lake1` set. The states are V9, water only, hills only and both. Weighted display luma uses 0.21 R + 0.72 G + 0.07 B on 0–255. Values below use these isolated PNGs. An earlier JPEG run also had verge enabled and has separate measurements.

| Fixed region | V9 | Both |
|---|---:|---:|
| 13.540 km near hill median | 79.60 | 80.87 |
| Same view far ridge median | 90.09 | 115.71 |
| Difference between ridges | 10.49 | 34.84 |
| 3.430 km summit standard deviation | 1.28 | 4.40 |
| Same view sky median | 207.48 | 207.48 |

| Water only, pixels that changed | V9 median | Water median | V9 standard deviation | Water standard deviation |
|---|---:|---:|---:|---:|
| 11.250 km | 68.8 | 70.6 | 4.6 | 6.0 |
| 11.940 km | 66.0 | 65.6 | 3.0 | 8.8 |
| 13.540 km | 65.0 | 66.6 | 2.8 | 12.6 |

The lower 164 rows matched byte for byte across the four states in all six cameras. The largest difference between the combined change and the sum of the two changes was 1 per channel, consistent with rounding at blended edges. Water alone at 3.430 km had one 1-level blue difference, with no water geometry visible. At 6.840 and 8.340 km the water switch changed zero pixels.

**Cost.** No additional mesh, draw, sampler binding, texture upload or vegetation instances. The 13.540 km shot stayed at 242,846 reported triangles and 55 calls. All six sets retained the same counts. Hills evaluate one broad noise function and exponential fog. Within the existing woodland bounds they can add one filtered RG read and four world-space noise calls. Water uses four noise calls, two power terms and analytic mixing. GPU time, driver motion and installed-game appearance still require measurement.

## Implementation

* In the candidate ground fragment include `distanceShader` and `waterShader` after the existing noise and receiver functions. Retain the raw slot 38 colour and pass it alongside the already shaded pixel, position, normal, distance, UV and current unit sun vector to `skyDistance`. Gate by slot, treatment and divider. Air off and points through 585 m keep their original colour. The full blend begins at 1,420 m. The hill response is independent of the water switch.
* Only the registered east-bank RG mask receives additional crown detail, subject to the existing chart, slope, luminance, height and range checks. Disabling woods preserves the broader atmospheric study. The independent Minami BA mask remains unchanged. Low valleys take more haze, high paths less. Snow shading uses the bright existing upper chart. No new cap or silhouette is generated.
* For slot 21 pass the already shaded Deep Blue pixel, position, distance and sun vector to `skyWater`. The static wind patches use the preview direction 0.8 east and 0.6 north. A grazing footprint estimate attenuates short detail with distance. The sky contribution increases as the reflection rises above the hills. This approximates reflected light with no scene copy. It cannot mirror a particular tree, structure or cloud.
* The CPU probe mirrors the actual display terrain about the lake at 723 m in the stage height reference. Drop the lake itself and any intersection before crossing the plane. At 1,056 × 594, before plant occlusion, 3,144/3,197 reflected rays met land at Minami, 14,336/14,336 at the opening and 20,178/23,253 on the final ridge. A wide, bright sky reflection across the lake would misread those views. The implementation uses a smooth angle response, calibrated to these observations.
* V9 camera sweep at 320 × 180, before individual plants, found slot 38 colour changes in 16 of 22 views. Fourteen had more than 10 changed pixels. Five exposed the lake. No changes appeared outside the eligible slot and range in this CPU pass. The six 1,056 × 594 checks evaluated identical points before and after moving the eye 0.556 m east. The largest channel shifts were 0.0772 on hills and 0.0321 on water, in 0–255 units. This isolates distance discontinuities. Screen resampling, new occlusion and vegetation motion still need moving review.

## Repeat for another road

1. Register the route's camera path, coordinate frame, display packets, material chart and capture controls. Use the real terrain mesh and its original height datum. Skyline uses local east, north and up metres from an EPSG:6676 survey. The local up origin is 907.9273 m. Archive the unchanged camera list, reference stills, feature masks and licence records separately.
2. At open views, trace which surface occupies the flat-looking patch. Measure range, normal, atlas location, texture brightness and evidence for vegetation. Reject unsupported regions, shore buffers, snow, buildings and chart seams before adding canopy detail. Regenerate crop, origin and scale for every route. The Skyline coordinates and atmospheric settings are local choices.
3. Mirror terrain about each confirmed water plane and measure the reflected land fraction by viewing angle. For uneven rivers or differing levels start a fresh surface model. Set filter scales against the new viewing distances and the actual wind direction. Preserve the established base finish.
4. Save matched four-way captures at the same time and sun, including one view with no water and one with no distant surface. Check additive error, fixed sky and road windows, geometry, roots and calls. Compare both directions in motion before making any release choice. The replay rejects changed Skyline sources so that it cannot quietly certify another stage.

## Local replay

Requires the current locked checkout, registered growth packets and Node. Use a new private review name each time. Omit `--references` when the private stills and V9 JPEG comparison are unavailable. Omit `--captures` when the four-way capture archive is absent. The two CPU panels show the actual z-tested landscape with full-resolution bilinear vista samples, approximate water mip selection, a neutral mask for non-landscape geometry and no plant occlusion. The WebGL wipe links directly to the original private PNGs.

```powershell
$env:PYTHONPATH = ".;src;.work/acr/ACRMapGenerator/src"
& .work/tools/uv.exe run --offline --frozen --no-sync python -B -m integrations.sky_distance_review review-b --references --captures --sweep
& .work/tools/uv.exe run --offline --frozen --no-sync python -B -m pytest -q -p no:cacheprovider tests/test_sky_distance.py tests/test_growth_ridge.py tests/test_visual_lake.py
node --test site/sky-distance.test.mjs
```

Open `.work/skyline/lab/distance/review-b/index.html` locally. The JSON record includes input identities, camera poses, named regions and layer measurements. The checks in `sky_distance_capture.py` pin all 24 source PNGs and the draw report.

Contains modified Copernicus Sentinel data 2023. SRTM data courtesy of USGS via Mapzen. 出典：静岡県 VIRTUAL SHIZUOKA（静岡県3次元点群データ） processed by Touge from Shizuoka Prefecture via AIGID, CC BY 4.0. © OpenStreetMap contributors, ODbL. 出典：国土地理院 for the summit bearing check. Keep [full project data credits](../DATA_SOURCES.md) with the study and preserve the private archive boundaries.
