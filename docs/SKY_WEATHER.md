# Skyline lighting and weather

[Open a wet bend](http://127.0.0.1:8711/growth.html?m=5700&yaw=-16&pitch=-6&mode=split&ref=v9&woods=1&fields=1&paving=1&weather=shower&mirror=1&clouds=1&cutface=1&bank=1&edge=1&leaf=1) in the private WebGL preview. Compare the sunlit control on the left with the preview on the right. Choose Candidate, pause the wind and change just the Weather menu for a controlled comparison. Look at white lines, the edge of the bank, the line of trees against the sky and how soon you can see the next bend. Copy view saves the camera and settings.

## What belongs where

In the original Assetto Corsa ecosystem, [Content Manager](https://acstuff.club/app/index.php) is the launcher and configuration interface. [Custom Shaders Patch](https://acstuff.club/patch/) extends the original game, including Weather FX. [Sol](https://www.overtake.gg/downloads/sol.24914/) and [Pure](https://peterboese.gumroad.com/l/pure) are Peter Boese's weather and graphics projects for that ecosystem. The useful ideas are coherent light, sky, atmospheric extinction and surface response.

[Assetto Corsa Rally](https://assettocorsa.gg/assetto-corsa-rally/) uses a customized Unreal Engine 5 with its own dynamic weather, daylight and changing surface conditions. We have no evidence that the AC extensions load into Rally. Touge's browser studies are original programs. They cannot change the driving simulation, tyre behaviour or visibility in Rally.

## Check the native input before a future build

```powershell
& .work/tools/uv.exe run --offline --frozen python -m scripts.sky_climate $StageJson --builder-source $AcrGeneratorPythonDirectory --country JP
```

The optional directory is the local `src/acr_map_generator` folder of a builder being evaluated. The inspector reads JSON and literal tables without importing third-party code. It records the spec digest, templates, country, basis for the assignment and source digests. Its estimate assumes the lookup order in the reviewed [weather module](https://github.com/icq4ever/ACRMapGenerator/blob/a956e4851bda3d8bf821878a00b4a785a4122e81/src/acr_map_generator/weather.py) and [scenery table](https://github.com/icq4ever/ACRMapGenerator/blob/a956e4851bda3d8bf821878a00b4a785a4122e81/src/acr_map_generator/export/scenery.py). Review the order again if either changes. The separate [builder step](https://github.com/icq4ever/ACRMapGenerator/blob/a956e4851bda3d8bf821878a00b4a785a4122e81/builder/tools/acr-additive/Weather.cs) handles native references.

The inspected Skyline spec, SHA-256 beginning `f4dc2a46`, assigns 35.25714° N, 138.97157° E, UTC+9 on July 15, 2025. Its location template is Alsace, its track and forward variant derive from Hafren South in Wales, and it has no explicit weather region. A separate newer builder offers six regions. With its tables `a54ac7b6` and `4c81bd32`, Japan lacks an explicit mapping and the default palette leads to Greece. This is a prediction for that newer code. Runtime climate remains unknown. Do not silently change the original spec or infer climate from the sky coordinates.

For a future native comparison, use disposable inputs and a supported region explicitly, record the actual references in the generated metadata and hold camera, time, tyres and surface state fixed. Verify dry and wet in separate runs. Use matched intervals to evaluate fog, shelter, road response, replay and performance. None of the preview checks prove that a given native template matches Hakone.

## Preview decisions

* Dry preserves the original weather path. Clearing rain leaves a partial film. Low cloud emphasizes valley extinction. Rain cloud softens direct shadows and adds a stronger film. Atmospheric colour depends on distance and the midpoint height relative to the eye. This follows the qualitative distinction in [Epic's height fog documentation](https://dev.epicgames.com/documentation/en-us/unreal-engine/exponential-height-fog-in-unreal-engine). The contrast values are art settings, with no calibrated visibility claim.
* A world-fixed pattern and filtered fine texture vary wetness over asphalt slots 2 and 11. White paint in slot 6 keeps its boundaries. Darker diffuse response and grazing-angle reflections follow the principles discussed in [Sébastien Lagarde's wet materials article](https://seblagarde.wordpress.com/2013/03/19/water-drop-3a-physically-based-wet-surfaces/). No puddles, drainage or wheel spray are inferred from this pattern.
* [Reflections](SKY_MIRROR.md) use visible colour and depth, with an approximate fallback for unseen surfaces. [Epic describes the screen-space limitation](https://dev.epicgames.com/documentation/en-us/unreal-engine/screen-space-reflections-in-unreal-engine). Draw the full wet image before clipping the control over it. Ten combined camera checks matched independent control and experiment renders on both sides of the divider. At 982 × 552, six poses and 180 samples, the isolated pass measured 0.54 ms median and 1.05 ms p95 on the local laptop GPU. Loading, other passes, different resolutions and native rendering need separate measurements.
* [Evolution Studios on Driveclub](https://blog.playstation.com/2014/07/08/first-look-driveclubs-dynamic-weather-in-action/) ties wind, cloud, precipitation and drying together. [Ubisoft on Far Cry 6](https://www.ubisoft.com/en-us/company/how-we-make-games/technologies/articles/simulating-tropical-weather-in-far-cry-6) uses exposure to exclude sheltered surfaces. The next checks are consistency at roof edges, visibility in motion, and whether transitions look plausible as rain clears.

The initial overcast scene left implausibly hard blue shade. Softening the direct component brought two sampled wet road patches from approximately 34 and 64 brightness levels to 43 and 62. Inspect other angles as well. A pleasing still can conceal temporal artefacts, flat slopes or unreadable lines.


## Rain and surface checks

The [moving rain pass](SKY_RAIN.md) uses the same clock as the wind. Falling rain selects Rain cloud, and switching to a different weather type disables drops. A copied paused view reproduces the phase. While driving, the previous eye position for exposure comes from the guide path and the chosen speed. The effect draws after the wet reflection to avoid reflecting screen streaks in the road.

Compare the [dry asphalt study](SKY_ASPHALT.md) independently. In the first integrated trial the scale of the filtered aggregate left stretches of the near road looking blurred from a seated view. The weather demo therefore keeps the earlier surface. The sharper cut-face shader produced more legible leaves at 8.34 km and 10.05 km with the same submitted geometry. Some large shapes repeat. Crown highlights retained better tonal separation using the second lighting curve. A preliminary treatment of the dark flank below Fuji adds visible tree groups at 3.43 km, but surface stretching near the crest still needs work. No new geometry was placed along that crest.
