# Skyline toll stations · 4.CE.008–009

The latest [neighbouring buildings and raised lettering](TOLL_NEIGHBOURS.md) are optional in the viewer. Use `buildings=0` in the comparison URL to see the original fascia.

The [combined build and local comparison](TOLL_INTEGRATION.md) add the wing paving and shaped exit kerb to these station models. The measurements below refer to the independent station study.

[Orbit the stations](http://127.0.0.1:8711/toll-booths.html) · [Read the survey sections](http://127.0.0.1:8711/index.html#m/4/toll-sections) · [Compare the approach from Nagao](http://127.0.0.1:8711/pass.html?project=skyline&layer=reference&vs=43&study=booths&gate=both&view=hakoneSign&map=0&tolls=1) · [Approach from Hakone Pass](http://127.0.0.1:8711/pass.html?project=skyline&layer=reference&vs=43&study=booths&gate=both&view=southSign&map=0&tolls=1)

These are two independent visual replacements on the linked Skyline stage. Both toll plazas fall on connections between survey sections. Distances are guide stations, increasing from Nagao toward Hakone Pass. No section flags, manual scenery overrides, terrain, lane boundaries, collision or game files change.

## Decisions from the survey

The [roof survey](TOLL_SURVEY.md) records the measured sections, errors and independent fits per flight strip. The [island and support survey](TOLL_BASES.md) records exposed platform ends and under-roof gaps. Elevations use original LAS metres. Plan coordinates use EPSG:6676 east, north. Dimensions below refer to the approximate fitted envelope. Panel residuals describe the roof fit within the 2019 dataset.

| Dimension or check | Hakone Skyline · Nagao | Ashinoko Skyline · Minami |
|---|---:|---:|
| Guide station | 749.0 m | 12,939.5 m |
| Maximum roof length × span | 15.55 × 17.35 m | 7.81 × 17.14 m |
| Roof centre above interpolated pavement | 8.79 m | 5.35 m |
| Roof panel error at 95th percentile | 33 mm | 25 mm |
| Added vertical shift of fitted roof | 0 | 0 |
| Main cabin body, proposed length × width × height | 4.82 × 1.36 × 2.59 m | 4.01 × 1.21 × 2.38 m |
| Model overhead gap on the existing lane | 5.097 m | 4.508 m |
| Closest low projection to lane / paint | 0.159 / 0.246 m | 0.138 / 0.223 m |
| Column and frame setback to lane | 0.532 m | 0.226 m |
| New triangles | 12,132 | 8,496 |
| Roof / frame / booth / islands / equipment | 3,096 / 4,632 / 1,260 / 504 / 2,640 | 1,464 / 2,460 / 1,500 / 1,344 / 1,728 |

**Hakone.** The measured compound gable has a projecting ridge, pitched outer panels, recessed gutters and turned edges. A single-slope gable would miss the knees. Six exterior support clusters follow the screens. Their taper, top bearing and inside faces are proposed. The [Shizuoka Road Corporation view](https://siz-road.or.jp/img/top_cate1.jpg) locates the staffed cabin to the left of the ridge when viewed toward Fuji. The [other approach](https://fuji3po.com/gotemba/img/nagao1.jpg) and [operator schematic on page 10](https://siz-road.or.jp/cms/wp-content/uploads/2026/11/R8%E7%89%B9%E8%A8%98%E4%BB%95%E6%A7%98%E6%9B%B8%EF%BC%88%E7%AE%B1%E6%A0%B9SL%EF%BC%89.pdf#page=10) help distinguish the two sides. The schematic is unscaled. The model places the cabin on the wider island at roof y −2.56 m. The old through lane passes outside the narrower island. Retain the existing route and leave the other bays undrivable. The headers, open trusses, wing screens, lettering, posts, planting and booth equipment are an interpretation of the photographs.

**Ashinoko.** The flat-looking roof turns 6.70° clockwise relative to the guide and drops 0.282 m toward its left edge. The [2025 entrance view](https://www.ashinoko-skyline.co.jp/2025/09/26/2025092602/) shows the individual blue plates, suspended distances and booth finishes. The [2026 oblique view](https://www.ashinoko-skyline.co.jp/2026/05/30/2026053001/) separates the paired V frames and two tiled cabins. The smaller cabin is estimated at 3.51 × 1.19 × 2.38 m. Keep the blue legend facing the pass. The negative-x side has plain trim pending a clear reverse reading.

The exposed island rows at Minami cross the guide anchor at about v −1.25, +4.05 and +9.50 m. A full-width continuation would cut across the archived driving surface. In the model the outer row follows the roof at y −5.47 m. The other rows follow the lane at y = −0.93 + 0.083(x + 0.48) and y = 5.32 + 0.074(x − 0.25) m in roof axes. The centre cabin sits at y −0.73 m. The final model shortens the middle bed to 17.15 m and narrows it to 1.36 m. This is a local compromise specific to the preview. The measured fit remains in [the register](../routes/skyline.toll-survey.json).

**Equipment.** The fare boards are original redraws using the [Hakone](https://siz-road.or.jp/price/) and [Ashinoko](https://www.ashinoko-skyline.co.jp/about/route/) tables reviewed on 29 December 2026. Small notices, window arrangement, frames, underside structure, trim depths, glass reflections and equipment positions are estimates. Lens colours are static. No gate movement, temporary closures, workers, vehicles or operational sign control is inferred. These are mixed-date reconstructions. See [source credits](../DATA_SOURCES.md).

## Checks and outstanding work

* The headroom check intersects the exported triangles with Build 43 lane triangles in plan. It tests the height difference at every intersection vertex, taking the lower endpoint for edge-on faces. The civil and archived lane triangles must match. The 4.50 m visual target follows the ordinary carriageway example in [MLIT's clearance explanation](https://www.mlit.go.jp/road/sign/pdf/kouzourei_full.pdf#page=70). No determination of statutory applicability or on-site clearance is implied. At Minami the first hanging equipment layout gave 4.377 m. Shorter brackets raise the signals 0.20 m and light housings 0.19 m, with a shallower header. The fitted roof height is unchanged. The remaining 8 mm above the target is smaller than the uncertainty.
* All proposed triangles reaching below 3.5 m relative to the centre datum are projected in full against the through road and both paint versions. The 0.10 m test is a model overlap guard. The measured side gaps are to new pieces only. The ten frame foot centres intersect the displayed terrain, apron or retained kerbs. Their inferred below-ground extensions allow contact. The separate apron overlaps and footing elevations are in the receipt.
* Neither model blocks any of 5,076 driver or 564 chase-camera segments across both directions. See [test positions and limitations](TOLL_SURVEY.md). Six pass cameras cover both approaches and the counters. A paired native build, replay and drive remain open under 4.CE.006.
* The independent station study preserves the original kerb, nose, reflector and tip hazard meshes. Small square kerb remnants can show at rounded ends. The [combined comparison](TOLL_INTEGRATION.md) corrects the **33 mm** pavement exposure near 754 m. The packaged check remains open under [4.157](EXIT_KERB.md). The environment artist checked all five new island footprints and 1 m perimeters on [the B43 paving study](TOLL_PAVING.md). Its wing extension covers the exposed 10.45 m² strip at Hakone and reaches under the wall. Recheck the masks if island footprints change.

## Handoff and replay

Use the [generator](../integrations/toll_models.py) and numbered survey register. Keep original build parents. The local outputs are ignored by Git. On the Windows workstation use the existing locked environment and installed fonts. After the [survey replay](TOLL_SURVEY.md) and the earlier civil, [sign](ROUTE_SIGNS.md) and paving studies, run from the project root.

```powershell
uv run --frozen python -m integrations.toll_models
Copy-Item .work/reviews/toll-models/survey.png site/generated/projects/skyline/toll-models/survey.png
uv run --frozen python -m pytest tests/test_toll_models.py tests/test_toll_survey.py tests/test_toll_sightlines.py -q
node --test site/civil-study.test.mjs site/toll-booths.test.mjs
```

The local output folder is `build/skyline/toll-models`. Standalone `hakone-toll.glb` and `minami-toll.glb` use roof-centre pavement pivots, with X forward, Y up and Z right. The matching `-booth.glb` files use the same pivots and contain just the ticket houses. Use either `-registered.glb` individually, or `skyline-toll-stations.glb` together. Registered files use B43 frame `a4d5ebe7fbf8424ccc68` in local east, up, south metres, the same as the civil GLB. Use only one copy of each station.

The receipt `skyline-toll-stations.json` gives the B43 origin, local bases, input and asset hashes, coverage and sightline checks. Its replacement ranges are zero-based, end-exclusive triangle ordinals on the specified parent meshes. `footprints.json` contains the eight plan projections in full-precision WKT. The local viewer uses interleaved ENU positions, normals and UVs. Each station has five material groups with a shared 2,048 × 2,048 RGB atlas, about 2.12 MB compressed. No extra source imagery is needed to render the models.

| Remove only for the enabled station | Hakone triangles | Minami triangles |
|---|---:|---:|
| B43 touge_plaza_sand / mist | 32 / 0 | 0 / 20 |
| B43 touge_plaza_steel | 148 | 144 |
| B43 touge_plaza_glazing / roof | 20 / 20 | 20 / 20 |
| B43 touge_plaza_hazard, post sleeves only | 80 | 80 |
| 4.CE.007 route_signs, lettering and hangers | 48 | 360 |

Keep every other triangle, especially remote signs, posts and marker supports. The dashboard admits only named, digest-checked replacements. The original, either station and both are selectable. The paving toggle remains independent. The game package and installed stage stay with the project lead.
