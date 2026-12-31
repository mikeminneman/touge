# Lake Ashi in the rear half of Skyline

**Recommendation** — Keep the six-crest option for visual review. At the opening on the left, the water has fewer bright smudges and a darker band along the distant shore. At the final ridge the surface is noticeably calmer. Rain still veils the water. Pale strips on the far shoreline and the smooth silhouette of the near bank remain visible.

Compare the [existing water](http://127.0.0.1:8711/growth.html?m=11450&yaw=-31&pitch=-7&fov=94&mode=after&ref=v9&air=1&trees=1&woods=1&fields=1&distance=1&water=1&phase=7) with the [new lake](http://127.0.0.1:8711/growth.html?m=11450&yaw=-31&pitch=-7&fov=94&mode=after&ref=v9&air=1&trees=1&woods=1&fields=1&distance=1&water=1&lake=1&phase=7). Also check the [final ridge](http://127.0.0.1:8711/growth.html?m=13540&yaw=-50&pitch=-2&fov=94&mode=after&ref=v9&air=1&trees=1&woods=1&fields=1&distance=1&water=1&lake=1&phase=7). These are lightweight local comparisons. The measurements below use full captured scenes.

## What changed

The [original water study](SKY_DISTANCE.md) inferred reflected land from elevation angle. Two rays at the same angle can face quite different surroundings. From 11,450 m, 38% of reflected samples hit land in the terrain model. A turn towards the lake at 11,940 m changes that share to 100%.

`site/sky-lake.mjs` uses six broad groups from the displayed terrain around the lake. Positions are local east, north and up metres from the registered EPSG:6676 frame. The reference lake height is 723 m, or −184.9273 m relative to the stage origin. The groups use rounded crest positions and heights above that plane. Their radii approximate the surrounding slopes. They affect only a colour calculation.

For a point on the water, let **v** be the horizontal unit bearing of the reflected ray, **a** the horizontal vector to a crest and *s* the upward slope of the ray. Model the hill as a rounded cap of height *h* and radius *r*, with *k = h/r²*. Its height above the ray at distance *t* is *h − k |a − t v|² − s t*. The maximum occurs at *t = max(0, a · v − s / (2 k))*. Restricting the search to positive distances excludes the path before the reflection. A range-weighted soft transition across the highest apparent ridge approximates a rough water surface.

The treatment retains the [Deep Blue base](CUTBANK_LAKE.md), the incoming sun, the east 0.8 and north 0.6 wind axis and four world-space noise evaluations. It attenuates the shortest waves at grazing angles. The original atmosphere still supplies the base colour. The existing wet lighting and [shower path](SKY_VEIL.md) run afterwards. There is no scene copy, additional texture or sampler for the lake. The result cannot reflect a specific tree, cloud or boat.

## Matched browser captures

The project lead captured 13 dry and 10 wet poses at 1,002 × 564. Each triple used existing water, then Lake, then existing water again. Every restored RGB image matched its original. Triangles, calls, branches, tufts and plants matched throughout each triple. At 11,450 m in daylight the scene retained 260,907 triangles and 83 calls. GPU time and high-speed motion remain unmeasured.

The table uses pixels with any RGB change between the first two images of each pair. Luma is 0.2126 R + 0.7152 G + 0.0722 B in display values from 0 to 255. Standard deviation indicates local contrast. The dry and wet comparisons have different pixel populations.

| Timed m | Dry pixels | Dry median | Dry standard deviation | Storm median |
|---:|---:|---:|---:|---:|
| 10,950 | 22,774 | 77.5 → 81.4 | 11.9 → 6.8 | 145.8 → 145.1 |
| 11,450 | 37,348 | 76.5 → 78.6 | 11.9 → 7.8 | 137.0 → 137.7 |
| 11,940 | 7,006 | 66.3 → 64.6 | 9.6 → 6.5 | 138.7 → 137.9 |
| 12,450 | 14,030 | 72.4 → 74.3 | 14.7 → 7.7 | 138.8 → 138.0 |
| 13,500 | 9,261 | 63.7 → 64.6 | 9.5 → 6.5 | 132.9 → 132.9 |
| 13,540 | 19,390 | 67.7 → 65.8 | 15.1 → 7.4 | 131.8 → 130.9 |

The four dry controls at Fuji, Mikuni, 11,691 m and 11,742 m had no changed pixels. Wet Fuji also matched. A two-pixel expansion of the CPU water mask missed seven dry and four wet differences. Ten were within seven pixels of the shoreline, at most three display levels per channel. One wet-camera difference fell on asphalt at Minami, pixel (258, 527), measured from the upper left. Only blue changed, 59 → 58. The wet road reflects the scene, a possible explanation. The test cannot establish the cause. All other pixels in the bottom 130 rows of the 23 comparisons were identical. The material itself runs only on slot 21.

## Terrain check and replay

The private CPU study used V9 `bceeb93f22d4a11d` and the original slot 21 geometry. Rasterize the local foreground and vista with [the CPU camera](../integrations/sky_distance_raster.py). Mirror the displayed terrain about the water plane, exclude the water itself and ignore intersections before the plane. Compare the resulting land and open-sky classes with the sign of the maximum crest margin before roughness. This is a fit check on the terrain used to choose the profiles. It gives no independent accuracy claim for the real lake.

* 156,169 of 165,254 rays agreed across nine poses (94.5%). A simple threshold at the midpoint of the earlier angle response agreed on 78.6% before wave variation. The weakest tested crest agreement was 91.8% at 11,620 m.
* At 11,450 m, the 5th–95th percentiles of daytime luma narrowed from 59–97 to 64–88. Low sun narrowed 59–98 to 65–89. The simulated storm median shifted by less than 0.7 in each pose. This approximation uses a representative mip estimate and omits foreground plants and screen effects.
* Holding points and base colour fixed, move the camera 0.556 m east, west, north and south. The largest shift was under 0.044 per channel. This isolates the direction calculation from image resampling and changing occlusion.

The local archives are `.work/skyline/lab/ashiglass`, `ashiglasswet` and `south-weather`. The last contains the private replay scripts and results. Use wind 0.25 and phase 7 for daylight, wind 0.65 and phase 10 with the moving shower for rain. Eye height is 1.40 m with lateral offset −1.45 m. Timed browser poses use 94° horizontal field of view, yaw −31° and pitch −7°, except 11,940 m at −66° and 0°, and 13,540 m at −50° and −2°. Numbered cameras retain their stored settings.

For the CPU check use 982 × 552 at 10,950, 11,450, 11,500, 12,450 and 13,500 m and 1,056 × 594 at 81° field of view for the four other poses. The latter are 11,250 m (−39°, −10°), 11,620 m (−60°, −7°), 11,940 m (−66°, 0°) and 13,540 m (−50°, −2°). For another route, establish the local water plane and derive new ridge groups before repeating the mirror test.

```powershell
& .work/tools/uv.exe run --offline --frozen --no-sync python -B -m pytest -q -p no:cacheprovider tests/test_sky_lake.py tests/test_sky_distance.py
node --test site/sky-lake.test.mjs site/sky-distance.test.mjs
```

The synthetic tests need no survey archives. With the private V9 packets and captures present, set `$env:PYTHONPATH` to `.;src;.work/acr/ACRMapGenerator/src` and run the locked Python interpreter on `.work/skyline/lab/south-weather/replay.py --fresh` and `.work/skyline/lab/south-weather/check.py`. These studies have no effect on game content, physics or installation.

SRTM courtesy of USGS via Mapzen. Contains modified Copernicus Sentinel data 2023. 出典：静岡県 VIRTUAL SHIZUOKA（静岡県3次元点群データ） processed by Touge from Shizuoka Prefecture via AIGID, CC BY 4.0. © OpenStreetMap contributors, ODbL. Retain the [source credits](../DATA_SOURCES.md) with comparisons.
