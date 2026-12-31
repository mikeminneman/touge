# Lake Ashi foreground ridges · WebGL preview

Use the local [bend control](http://127.0.0.1:8711/growth.html?m=11742&yaw=0&pitch=-4&mode=after&trees=1&air=1&woods=1&fields=1&paving=1&ridge=0) and [bend treatment](http://127.0.0.1:8711/growth.html?m=11742&yaw=0&pitch=-4&mode=after&trees=1&air=1&woods=1&fields=1&paving=1&ridge=1). The matching [ridge control](http://127.0.0.1:8711/growth.html?m=13540&yaw=-50&pitch=-2&mode=after&trees=1&air=1&woods=1&fields=1&paving=1&ridge=0) and [ridge treatment](http://127.0.0.1:8711/growth.html?m=13540&yaw=-50&pitch=-2&mode=after&trees=1&air=1&woods=1&fields=1&paving=1&ridge=1) show the different vegetation around the last opening. The paired URLs keep the rest of the candidate fixed. The team viewer follows the latest preview. Nothing here changes an installed stage.

## Diagnosis and result

The nearer slopes use slot 38, the original regional chart inside the 4,096 atlas. They fall inside the former 950 m start of the far-shore treatment. Filtering that chart alone cannot recover the missing stand structure. The CPU check projects the registered preview triangles before plant occlusion using the original 1,056 × 594 camera. Distances below span the 5th to 95th percentiles of vista hits.

| Timed m | Guide m | Tested screen window | Range | Distinct regional texels | Treated hits |
|---|---|---|---|---:|---:|
| 11,742 | 12,000.095 | x420–630, y208–228 | 268–350 m | 63 | 174/176 |
| 13,540 | 13,797.505 | x360–620, y296–326 | 339–410 m | 40 | 231/231 |

An 80 × 60 m patch above the bend had 4,725 valid ground cells, only 18 with repeated high returns. A corner intersects historical MOE 560100 golf and turf. On the right side of the final ridge, 9,277 of 9,824 valid cells in the 110 × 140 m check had high returns. This supports a muted open green at the bend and broken woodland at the ridge. The central ridge lacks airborne coverage in places. Its lower-contrast variation is a visual estimate from satellite colour. The treatment is independent of placement, species and exact mowing state.

In the renderer team's matched 982 × 554 V8 captures the bend sample at (416,194), 82 × 15 pixels, moved from mean RGB (76,79,82) to (81,85,54). Luma standard deviation rose from 2.42 to 4.15. The road control at (100,260), 780 × 202 pixels, stayed identical. The draw report kept 978,380 faces in each view. The trace also checks positions 12 timed metres earlier and later. These sparse probes do not measure GPU time, flutter or in-game appearance.

## Registration and cost

The optional mask uses local east and north metres from frame `a4d5ebe7fbf8424ccc68`. Columns increase east, rows increase north. The southwest cell corner is (2144, −8664) and centres advance by 3 m. Keep the existing 672 × 608 east-bank RG channels. Interleave the new bytes as B for coverage and A for woody structure. The new lookup uses its own coordinates. Sample BA at `(xyz.xy - vec2(2144., -8664.)) / vec2(2016., 1824.)`. Use linear clamp and the existing sampler. The two new channels add 817,152 resident bytes and 130,219 compressed packet bytes. The optional shader reads the local mask and evaluates world-space detail at 39.7, 10.8 and 4.35 m inside supported areas.

Allow only the candidate side of slot 38 with U below 0.5, woodland enabled and range 100–950 m. Fade in by 175 m and out from 660 m. Keep the existing distance grade. The 20 m Sentinel scene classification, 10 m colour, mapped human uses, guide setback, water buffer and inward fade restrict the effect. Resampling onto a 3 m grid adds no measured spatial precision. The original regional atlas, detail chart, old RG packet, plants, road and collision stay unchanged.

## Replay

From the project root with the existing locked environment, original data and Node available, select a new private output directory. The trace uses the pinned canonical mask under `.work/skyline/growth-hills/ridge/`. Omit `--captures` if the two V8 reference sets are absent.

```powershell
$env:PYTHONPATH = ".;src;.work/acr/ACRMapGenerator/src"
& .work/tools/uv.exe run --offline --frozen --no-sync python -B -m integrations.growth_ridge .work/skyline/growth-hills/ridge-check
& .work/tools/uv.exe run --offline --frozen --no-sync python -B -m integrations.growth_ridge_trace --captures
& .work/tools/uv.exe run --offline --frozen --no-sync python -B -m pytest -q -p no:cacheprovider tests/test_growth_ridge.py
```

Released to the viewer team for local comparison only. The replay produced the same manifest `126d1ded56f8…` and packet `bff426f234c8…`. Keep the source and output private. When transferring the method, trace the new display mesh and register a new crop and exclusion set before selecting colours.

Contains modified Copernicus Sentinel data 2023, scene S2A T54SUE of 17 May. 出典：静岡県 VIRTUAL SHIZUOKA（静岡県3次元点群データ）. Touge processed the FY2019 laser data from Shizuoka Prefecture via AIGID under CC BY 4.0. © OpenStreetMap contributors, ODbL. Historical context from 現存植生図2024（環境省生物多様性センター）, processed by Touge. See [project data credits](../DATA_SOURCES.md).
