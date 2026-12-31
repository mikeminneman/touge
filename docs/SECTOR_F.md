# Southern Minami and Lake Ashi

[Visual] Section F covers timed 11,300 m through 13,596.883 m. Both shoulders were inspected every 50 m in V9 and in the lighting comparison. Four more paired views at 11,200 and 11,250 m check continuity with E. This is an optional browser study. No planting, contact mesh, event, road or game files changed.

## See it locally

- [Final ridge and Lake Ashi](http://127.0.0.1:8711/growth.html?m=13540&yaw=-50&pitch=-2&mode=split&ref=v9&woods=1&fields=1&paving=1&distance=1&water=1&clouds=1&shelf=1) has the largest unobstructed change. Drag the divider and toggle **Lake slopes**. Use After to isolate that switch with the other settings fixed.
- [View through the bend](http://127.0.0.1:8711/growth.html?m=11742&yaw=0&pitch=-4&mode=after&ref=v9&woods=1&fields=1&paving=1&distance=1&water=1&shelf=1) retains the more open ridge.
- [Right-hand grass strip under the trees](http://127.0.0.1:8711/growth.html?m=12400&yaw=31&pitch=-7&fov=94&mode=after&ref=v9&woods=1&fields=1&paving=1&shelf=1) is off to the right. It is outside the straight-ahead comparison.
- [Exposed cable](http://127.0.0.1:8711/growth.html?m=13150&yaw=-31&pitch=-7&fov=94&mode=split&ref=v9&woods=1&fields=1&paving=1&shelf=1) needs a geometry review. The lower runs and post bases disappear into triangular banks in both sets of images. Keep the left edge of the 13,050–13,200 m stretch clear for inspection.

## Shoulder review

Each review entry corresponds to one side at the start of a bin. The audit registered 192 captures including overlap. Lab used overhead light, transmission, distance, water and the Broad profile with its original 2,692 holds. The separate thicket trial was off. The evidence retains the earlier main and additional thicket vetoes separately. It grants no new plant clearances.

There are 140,563 candidate sites in the interval. Of 21,743 with grade ≥22° and pavement distance from 0.45 m to under 8 m, 19,778 matched ground within 0.265 m. The table counts sites with at least three occupied cells in their 3 × 3 m airborne neighbourhood. Neighbourhoods overlap. The last column counts a projected material weight gain above 0.01 using the independent route bank formula before distance fade.

| Timed m and side | Steep sites | Mid-height | High | Route bank gain |
| --- | ---: | ---: | ---: | ---: |
| 11,350 L | 266 | 262 | 0 | 0 |
| 11,600 R | 344 | 344 | 31 | 2 |
| 12,150 L | 741 | 741 | 488 | 162 |
| 12,200 L | 687 | 687 | 459 | 279 |
| 13,350 L | 504 | 504 | 500 | 396 |
| 13,400 L | 795 | 795 | 794 | 715 |
| 13,500 R | 622 | 622 | 537 | 356 |

The first two cuts already have median field weights near 0.9. Adding more of that tint does little for the broad blank face. Vegetation is investigating surface detail there. The [route bank comparison](SKY_VERGE.md) helps the lower cut on the finish ridge. The wooded areas behind the first landform lie on material 38, beyond the reach of either road treatment.

## Shelf colour

Use `shelfShader` from `site/sky-shelf.mjs` on the trial side of material 38 after the optional distance grade. Enable only with woodland and the foreground ridge. The response fades in from 72 to 97 m and out from 916 to 1,390 m. It uses the established [regional ridge map](GROWTH_RIDGE.md) at level zero. Dense masses receive more small-scale contrast than open ground. The light direction shifts the sample used for the shaded side. The finest detail fades out by 950 m. The shapes are procedural surface detail, with no inferred change in tree height or silhouette.

The two added windows below use local east, north and up metres in frame `a4d5ebe7fbf8424ccc68`. Subtract (43072.8238889594, −82134.17447920142, 907.9273217012517) from EPSG:6676 east, north and LAS height. No height correction was made.

| Window centre EN | Character | Checked 1 m centres with margin | Valid ground | Repeated upper returns | Minimum guide lower bound |
| --- | --- | ---: | ---: | ---: | ---: |
| 2793, −7465 | Dark woodland | 57,248 | 52,325 | 48,569 | 85.24 m |
| 2751, −8054 | Pale grass under the windbreak | 5,692 | 5,671 | 761 | 73.00 m |

Each window stays inside Sentinel vegetation with a green colour advantage. The open field allows brighter grass, with separate low-canopy checks. Airborne returns confirm the difference between these areas. The test checks every intersecting metre cell with an outer margin and excludes lake plus 40 m, guide plus 72 m and recorded obstacles plus another 7 m. A stand in the 11,550 m view crosses a UV seam. The first experiment stopped at that line, leaving a triangular patch. The approved window uses continuous local coordinates across both texture charts. General coverage from the existing blue and alpha channels stays regional.

An olive opening below the lake in view 15, near 3,805 east and −7,935 north, lacks airborne coverage. Neighbouring satellite cells differ in colour and vegetation class. Retain the weaker coverage there. The texture cannot fix the sharply cut silhouette in the foreground.

## Results and cost

The half-resolution terrain pass found a luma difference of at least one display value in 56 of 92 F shoulder views before plant occlusion. It leaves the 48,619 sampled water fragments in place. The 12,400 m right camera has 823 changed samples. The separate live straight-ahead control at that distance has none.

In ten matched 1002 × 564 viewer comparisons the submitted triangle, plant and draw counts were unchanged. View 15 retained 242,846 triangles and 55 draws. Its central woods at x 375–482, y 288–306 changed from mean luma 69.10 to 65.02. Mean absolute horizontal difference rose from 0.80 to 3.09. Sky and water control patches remained byte-identical. This measures texture visibility. It does not measure GPU time or certify an in-game drive.

The module is 2,452 bytes or 1,228 bytes with zlib level 9. There are no new image downloads, sampler units, draw calls or mesh data. Active material fragments use at most one existing mask lookup and seven noise evaluations.

## Replay and transfer

Run the locked environment from the checkout root with private V9, landscape and sweep registrations. Command-line writers refuse to overwrite a receipt. For a read-only replay call the corresponding `audit()`, `replay()` or `proof()` function directly.

```powershell
uv run --frozen python -m integrations.sector_f
uv run --frozen python -m integrations.sector_f_shelf
uv run --frozen python -m integrations.sector_f_trace
uv run --frozen python -m integrations.sector_f_capture
uv run --frozen pytest -q tests/test_sector_f.py tests/test_growth_ridge.py tests/test_sky_distance.py
```

Private receipts are under `.work/skyline/lab/sectors/f`. The review, audit, shelf projection and capture hashes begin `c71cb48d`, `4b39e956`, `f0bc58c3` and `6343161a`. The shader hash begins `e559bdbd`. The projection uses the same camera, registered packets and field coordinates as the preview, without leaf occlusion, GPU filtering or contact shadows. The capture check uses the lead's separate soil2 series.

On another road, establish its own survey origin and height datum, register the paired cameras, verify both sides of each bin, then trace exposed pixels to their actual surfaces. Compare the existing material response with local support before proposing a new layer. Refit any geographic windows against that route's airborne and colour records and exclusions. Recheck both UV charts, shoulders, held openings and a control angle that should show zero change. Discard these specific window positions and digests when changing routes.

[Source register](../DATA_SOURCES.md) · Contains modified Copernicus Sentinel data 2023 from 17 May. 出典：静岡県 VIRTUAL SHIZUOKA（静岡県3次元点群データ）を加工して作成。 Shizuoka Prefecture FY2019 via AIGID, processed by Touge, [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Habitat priors from Japan Ministry of the Environment vegetation mapping. Road and exclusion context © [OpenStreetMap contributors](https://www.openstreetmap.org/copyright).
