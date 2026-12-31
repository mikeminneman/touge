# Varying repeated roadside shrubs

**Use Sprays for the local preview.** Start at [10,200 m](http://127.0.0.1:8711/growth.html?ref=v9&mode=after&m=10200&yaw=-31&pitch=-7&fov=94&sprays=1&leaf=1&meadowSoft=1) for the woody shrubs, then [11,150 m](http://127.0.0.1:8711/growth.html?ref=v9&mode=after&m=11150&yaw=-31&pitch=-7&fov=94&sprays=1&leaf=1&meadowSoft=1) for bamboo. Change `sprays=1` to `ridgeHedge=1` for the earlier appearance. At [9,350 m](http://127.0.0.1:8711/growth.html?ref=v9&mode=after&m=9350&yaw=-31&pitch=-7&fov=94&sprays=1) the repeated round clumps in the foreground remain conspicuous. Sightline and group rules keep these clumps unchanged.

## Field references

The Forestry and Forest Products Research Institute identifies Hakone-dake as a small-leaved form of *Pleioblastus chino*. Its garden photographs show dense overlapping foliage, uneven leaders and narrow pointed leaves. [Species record](https://www.ffpri.go.jp/fsm/business/jumokuen/06_ha/hakonedake.html), [stand](https://www.ffpri.go.jp/fsm/business/jumokuen/06_ha/documents/hakonedake1.jpg), [leaves](https://www.ffpri.go.jp/fsm/business/jumokuen/06_ha/documents/hakonedake2.jpg).

The Kanagawa vegetation survey includes Nagao among its plots and describes mature stands roughly 2–2.5 m tall with a sparse understorey. A separate Hakone field study distinguishes established 2–4 m stands from 1–2 m growth colonising former silvergrass. [Kanagawa survey, printed page 11](https://www.biodic.go.jp/reports2/2nd/vgt_14/2_vgt_14.pdf#page=16), [Masashi Kato, section ハコネダケ群落](https://ynu.repo.nii.ac.jp/record/4922/files/kato_masashi-thesis.pdf).

The Minami ride shows an uneven wall above a tawny bench and green verge. [Japan Riding, Food and Sightseeing at 36:44](https://www.youtube.com/watch?v=CvvTgq8tEio&t=2204s), [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). See [the local comparison](SKY_BAMBOO.md). The references inform appearance only. Exact roadside species, cutting history and individual heights remain uncertain. The two existing models represent broad growth forms. No reference imagery entered the assets.

## What changes

The existing [Ridge](SKY_BAMBOO_RIDGE.md) artwork gives selected shrubs more lateral growth and narrower, irregular crowns. The selector uses it on **7,827 additional roots** across 175 timed 50 m bins. All original coordinates, scales, rotations, atlas pixels, wind rules and three levels of detail remain fixed. No plants are added. The existing Ridge set of 6,865 stays intact. Its union with Sprays contains 14,692 rows.

1. Use the registered V9 root frame in local east, north, up metres, JGD2011 zone VIII, relative to the project vertical origin of 907.9273217012517 m. Project each root to the nearest horizontal drive segment and interpolate timed metres. Of 52,359 hedge rows, 45,938 belong to the main proposal. The 6,421 optional roots receive no further edits.
2. Consider main roots within 16 m of the centre in [700, 4,000) and [7,000, 13,050) m. Of 20,896 candidates, 515 have earlier holds. All 829 earlier holds remain in force over the route. Check the unchanged wind pins separately.
3. Retain the earlier shape for another 2,237 possible raised sightline conflicts. The Ridge sweep runs in both directions in five overlapping windows. Only the station labels move. Each test root is at least 200 m inside the window. Eyes at 1.4 m every half metre use the appropriate 1.45 m lane offset. Targets 10–55 m ahead use three lateral positions and heights of 0.4 and 1.2 m. The 5 m group hulls and 12 cm cylinder allowance deliberately protect space between samples.
4. Require two other main plants of the same model within 2.65 m, each with a shorter-to-taller height ratio of at least 0.75. Of 13,688 eligible, choose coherent groups in staggered 3.8 m longitudinal and 4 m lateral bands. Reverse the group choice for approximately one in seven seeds. The result contains 4,383 Bamboo and 3,444 Coppice. A small or isolated cluster can stay unchanged.
5. Load `sprayShapes(meta, ridge)` after Ridge. The browser verifies the V9 source and checksums for both earlier row maps, reads one private packet, then appends to independent copies. The same sets drive the visible and shadow passes. The 4,341 zero-based start/count runs cover 95 proposal packets. Adding the selector costs 16,626 compressed bytes, 38,157 decoded. It reuses all six Ridge meshes.

## Separating shape from colour

The CPU comparison samples 24 azimuths at 96 pixels per model metre with the original atlas and alpha at least 40/255. The table reports average opaque crown width (1.10–1.62 m) divided by mid-stem width (0.33–0.77 m) at unit scale, using the near mesh. The independent swaps isolate texture coordinates from geometry.

| Model | Edge | Ridge UV only | Ridge positions only | Both |
|---|---:|---:|---:|---:|
| Bamboo | 0.992 | 0.980 | 0.820 | 0.798 |
| Coppice | 0.906 | 0.800 | 0.648 | 0.594 |

Shape has the larger effect. Lighting can reduce the repeated bright bands but leaves identical crown outlines. Near Bamboo generates 10.5% more pre-depth triangle samples in this profile, Coppice 1.8% fewer. These are texture workload indicators. Frame time remains unmeasured.

The independent 982 × 552 left bank replay uses yaw −31°, pitch −7°, horizontal field of view 94°, eye height 1.4 m and lane offset −1.45 m. It depth-tests main hedge roots within 56 m against the registered terrain. It omits the other plants, lighting, wind and filtered texture sampling. The changed-owner column includes exchanges between two shrubs, as well as changes to the outer silhouette.

| Timed m | Foreground model | Ridge hedge pixels | Sprays hedge pixels | Changed owner | Added rows left, next 25 m |
|---:|---|---:|---:|---:|---:|
| 1,500 | Coppice | 119,167 | 118,596 | 12,089 | 17 |
| 2,700 | Bamboo | 160,620 | 160,913 | 7,468 | 44 |
| 9,350 | Bamboo | 136,939 | 135,681 | 6,256 | 52 |
| 10,200 | Coppice | 154,350 | 150,643 | 27,163 | 32 |
| 11,150 | Bamboo | 123,035 | 123,056 | 32,213 | 52 |
| 12,300 | Bamboo | 152,040 | 151,799 | 16,046 | 30 |

## Hardware preview and limitations

The private `sprays1` and `sprays1r` sets contain 20 matched 1,002 × 564 views including fixed cameras 17 and 6. Each restored Ridge image matched its initial RGB pixels exactly. Branch, triangle, tuft and plant counts held across all pairs. Additional draw calls ranged from zero to six. Central controls at 4,000, 4,200, 4,800 and 5,700 m remained pixel identical.

| Timed m | Left changed pixels | Right changed pixels | Visual check |
|---:|---:|---:|---|
| 1,500 | 42,465 | 11,069 | Broken crowns on the steep face, a few dark pinched bases remain |
| 2,700 | 16,387 | 16,851 | Better groups farther along, round front silhouettes remain |
| 9,350 | 11,109 | 2,130 | Irregular upper fringe, prominent front row still repetitive |
| 10,200 | 86,444 | 2,263 | Stiff upright stems give way to overlapping lower branches |
| 11,150 | 83,816 | 16,476 | Opposing leaders break the uniform left wall |
| 12,300 | 62,288 | 4,284 | More individual angled leaf groups at the left verge |

Changed means at least one RGB channel differed by more than eight levels. Foliage orientation looks coherent in these stills. Some very close leaves look stretched diagonally. There was no obvious new detached base, road overhang or rail interruption. The farther Bamboo switch still merits a moving comparison as its silhouette overlap fell from 0.759 to 0.747 in the [Ridge switch study](SKY_BAMBOO_RIDGE.md). These are local viewer results only.

## Clearance and repeatability

The full and packed transforms retain all 120 support samples per model and the transformed top at each 144/56/16-triangle level. The smallest radial and overhead allowances were 51.21 and 13.79 mm. The wind enclosure test covered 2,348,100 corners. The registered 279,600 road targets retained 270,506 open rays and 164 unsupported samples. The line table matched byte for byte. Both independent 40 m pavement passes tested 39,190,373 samples over 2,802 cameras each. The main and optional passes retained 5,605 and 5,618 occluded samples respectively with zero changes. These tests preserve earlier sightline reservations and leave unsampled views uncertain.

Use the local V9, Edge, Ridge and wind studies first. The first command can reuse the verified two-way reserve via `--cached`. The second writes only the accepted packet to the private viewer if `--publish` is included. All detailed records stay under `.work/skyline/lab/sprays`.

```powershell
uv run --frozen python -m integrations.sky_sprays
uv run --frozen python -m integrations.sky_sprays_road --publish
uv run --frozen python -m integrations.sky_sprays_proof
uv run --frozen pytest -q tests/test_sky_sprays.py tests/test_sky_bamboo_ridge.py tests/test_sky_wind_pins.py
node --test site/sky-sprays.test.mjs
```

| Private receipt | SHA-256 |
|---|---|
| Two-way reserve | `c56d7a5bd302099443c8379ce6cc3eadd188064992dbb08d77f19fd8565feb25` |
| Decoded selection | `f743919826e89966cc4dc513150366d5f564aa344bdac28d2e042f2ff8cff3ec` |
| Browser packet | `63f12793225325b8aa58abe955e434e5655bd79efa0524600ed2f11e78c18c78` |
| Selection and margins | `81eff59ebe3766fbc4f5865e3913e4324b1a52f95292c134ed6015ea65eea982` |
| Road replay | `78b8622feb8559dd3e56cc0cd0c87a597e3669286d94fdafe82ffec059db3189` |
| Independent profiles and cameras | `2c932438b0ec82e1372f8586a32fb880617873c3a76cf2e9f81ff45e6173fee7` |
