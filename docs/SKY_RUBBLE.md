# Southern stone and shoulder study

This opt-in local variant replaces the [stone comparison](SKY_CIVIL_EDGE.md) in one cell. Both wall faces use a lighter mortar joint. Only the bank at **13141.576–13157.041 timed metres on the left** changes shape. No installation or physics changes. Its displayed ground can sit **711 mm below collision**. Keep it out of a driving build.

## Reference and limits

The [southbound recording around 39:18](https://www.youtube.com/watch?v=CvvTgq8tEio&t=2358s) supports a low dark, rough retaining face. The route association follows the sequence from the toll to the hairpin. The footage does not identify the precise stone, toe width, drainage type, joint colour or endpoints. No imagery or audio was imported.

FY2019 class 2 returns show a sharp step. The road-side strips 0.20–0.30 and 0.30–0.40 m from the reference line both have median elevations 3 mm below the original fitted foot. The bank-side strip 0.10–0.20 m away is about 1.275 m higher than that foot. Preserve the stone crest as a hypothesis. Correct the lower slope only where the measurements and protected features permit it. Some plants sit on high terrain close to the stones. Their existing supports limit the correction.

Local coordinates are east, north and up in metres in the V9 control `bceeb93f22d4a11d`, B43 frame `a4d5ebe7fbf8424ccc68`. Add the index origin for EPSG 6676 east and north and raw LAS height. No change to the guide, timings, signage, road, collision, planting or manual overrides.

## Local comparison

Use `.work/skyline/lab/civil-edge/rubble/index.json` in place of stone. SHA-256 `7cf2f586f8867eafe48187dc0126325092ba51d23fb6a7eae07ee47c14fc378e`. The group is `rubble_hypothesis`, with key `25_-66` against the **original** V9 cell `72d3ede49d1c276cdcc94c31305c0d9ae96884b924bfdedd5e28484223e229b6`. Whole replacement `b338ab33e09beb2ea8e1681c069e974d0f6ed9ae65b7e109181613e634205ead.bin`, 828439 bytes. Require the exact keys, origin, frame, source digest and ordered change list [1, 12, 30, 31, 34]. The two controls farther north are independent.

| Slot | Relative to the previous stone option |
| --- | --- |
| 1 | 153 parent faces become 3566 faces, 2655 additional vertex records |
| 12 | 144 parents become 1307 faces, 965 additional records |
| 30 | Same 6622 relief and core faces. UV on 312 mortar vertices moves from the darkest texel to a subdued mineral patch in the registered stone material. |
| 31 and 34 | Same removal of the two approved wire and support ranges as the stone study |
| All other slots | Identical vertex and index bytes |

The net geometry change from the earlier stone cell is 4576 triangles. Any optional roughness shader must be gated to this variant and slot 30 in the specified cell. All of that slot here is new stone. The geographic test for that cell is local east in [3200, 3328) and local north in [−8448, −8320). Keep the same material elsewhere.

## Shape and protection

1. Start from the pinned V9 triangles and the second registered wall profile. Measure a local low line from road-side returns between 190 and 410 mm out. Hold out every fourth half-metre bin. Require four returns per local 2.4 m window. Do not change the high bank to force a fit.
2. Split edges once for both adjacent parents. Retain original XY, reject any reversed triangle after float32 rounding and prune unsafe splits. Put the steep return inside the closed core. Match all 119 perimeter edges, total projected area and the original vertex lattice. New interior detail uses 2288 common plan points. Every affected face is within 0.950 m of the wall reference.
3. Pin 106 original parent triangles near plant centres. Freeze all child faces intersecting planting envelopes with a further 35 mm. Keep existing support, pavement and marker contacts. Lower only measured excess, by at most 700 mm per knot. In exposed soil, constrain gradients in twelve directions with a nominal 60° bound or the existing steeper gradient. The 538 concealed triangles are allowed a steep return inside the core. The exposed edited slope median is 40.5°, p90 62.6° and peak 71.4°.
4. Restore material attributes by interpolation from each original triangle. Keep duplicate positions coincident across UV and material boundaries. Orient normals using exposed area. Replay the final face sets against every original and proposed position, including unchanged faces sharing both soil slots.

| Audit | Previous stone | With the cut |
| --- | ---: | ---: |
| Minimum continuous visible height | 129 mm | 417 mm |
| Median of the 31 minimum span heights | 553 mm | 1005 mm |
| Median height range within a span | 231 mm | 170 mm |
| Median absolute error on 29 held-out returns | 333 mm | 259 mm |
| 90th percentile absolute error on those returns | 621 mm | 561 mm |
| Minimum seat below surface | 362 mm | 172 mm |

All 135 centres falling on the local mesh are unchanged. All 152 nearby plant envelopes were checked. Across their padded projections, splitting and float32 interpolation give a maximum absolute residual of 0.212 mm. The road, deck and paint have zero contact change. The largest projected ground residual under a road-edge sliver is 0.066 mm. Across affected faces the actual display change spans −700.254 to +0.309 mm after rounding. The original and new terrain touch the same 101 direct rays and 130 rays with 250 mm margins among 106249 protected segments. These are pre-existing terrain intersections. No new ray is lost.

Sampled depth comparisons at 13130, 13142, 13147, 13150 and 13155 with yaw −31°, plus reverse at 13165 and 13170 with yaw −149°, found no newly hidden road, marking, delineator or gap. At 13150 the face covered 16471 samples compared with 10513 in the previous stone study. These tests project the local opaque stage geometry at 491 × 276. They omit vegetation and alpha transparency.

## Reproduce

Use the [civil controls](SKY_CIVIL_EDGE.md) and the original private data on this workstation. For a read-only replay, the first command regenerates in memory and checks the saved bytes and full survey. Omit `--verify` only in a separate working copy to generate the original candidate.

```powershell
uv run --frozen python -B -m integrations.sky_rubble --verify
uv run --frozen pytest -q tests/test_sky_rubble.py
```

Attribution follows [DATA_SOURCES.md](../DATA_SOURCES.md). Shizuoka Prefecture VIRTUAL SHIZUOKA FY2019 LP Ground via AIGID, processed by Touge, [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). 出典：静岡県 VIRTUAL SHIZUOKA（静岡県3次元点群データ）を加工して作成。 Guide © [OpenStreetMap contributors](https://www.openstreetmap.org/copyright), ODbL. Visual reference *Hakone - Ashinoko Skyline Ride*, Japan Riding, Food and Sightseeing, 2 November 2026, CC BY 4.0.
