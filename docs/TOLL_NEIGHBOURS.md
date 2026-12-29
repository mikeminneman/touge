# Buildings beside the toll gates · 4.CE.011

[Compare Nagao](http://127.0.0.1:8711/pass.html?project=skyline&layer=reference&vs=43&study=booths&gate=both&view=nagaoYard&map=0&tolls=1&buildings=1) · [Inspect the Hakone name](http://127.0.0.1:8711/toll-booths.html?gate=hakone&view=approach) · [Open Minami bay](http://127.0.0.1:8711/pass.html?project=skyline&layer=reference&vs=43&study=booths&gate=both&view=southBay&map=0&tolls=1&buildings=1) · [Look across Minami](http://127.0.0.1:8711/pass.html?project=skyline&layer=reference&vs=43&study=booths&gate=both&view=southYard&map=0&tolls=1&buildings=1)

Choose **Buildings and lettering** to compare the revised surroundings with the earlier booth design at the same camera. The split shows Build 43 on the left. Use the **Hakone** or **Minami** switch to compare one station at a time. Set `buildings=0` to use the [4.178 station and pavement design](TOLL_INTEGRATION.md). This revision is a separate preview and model export. It does not rewrite the privately packaged trial.

## What the evidence supports

The [original eave outlines](../routes/skyline.landmarks.toml) and [roof register](../routes/skyline.toll-neighbours.json) use the same local guide frames as the toll survey. The guide runs from Nagao to Hakone Pass. In each tangent frame u points along travel and v to the left. Positions use EPSG:6676 east and north in metres, with original LAS heights. A total of 24,151 returns within the five primary roof envelopes support the fits. Overlapping flight strips share survey control. A smaller residual on these returns does not independently verify the shape.

| Building | Evidence | Model decisions and uncertainty |
|---|---|---|
| N1 · Nagao office | The [operator plan on page 9](https://siz-road.or.jp/cms/wp-content/uploads/2026/11/R8%E7%89%B9%E8%A8%98%E4%BB%95%E6%A7%98%E6%9B%B8%EF%BC%88%E7%AE%B1%E6%A0%B9SL%EF%BC%89.pdf#page=9) identifies the stepped building. [GAZOO’s roadside photograph](https://gazoo.com/pages/contents/drive/route/180125/02.jpg) shows the rising roof, pale shutters, dark frames and light gable. | Keep the rear notch, stepped frontage and the asymmetric ridge at 964.20 m. Three shutter bays, the low side door, window rhythm and a slender roof aerial are interpretations. The 16 elevated returns do not identify an aerial. |
| N2 · approach gable | A second ridge at 960.89 m has 255 supporting returns. It reaches u −46.91 m toward Gotemba. The plan shows a separate smaller building. | Retain the primary eave and model the cross-gable as a projection over the side entrance. The opening and use of this building are uncertain. |
| S1 · Minami gable | The [December 2024 winter view](https://www.ashinoko-skyline.co.jp/2024/12/22/asl-2/) suggests a broad dark opening with a narrow gable vent. | A recessed open bay has a concrete threshold. Aperture, interior depth and fittings are assumed. |
| S2 · long low building | The [February 2026 aerial](https://www.ashinoko-skyline.co.jp/2026/02/01/2026020102/) and survey show a darker, nearly flat long roof. Trees limit visibility. | The 15.7 × 7.4 m envelope and ridge level of about 911.76 m are the constraints. The rooftop cluster may be a vent. Door and window positions are estimates. |
| S3 · smaller low building | A pale rectangular roof is visible beside the bend in the same aerial. Its ends are partially hidden. | Use the 9.9 × 4.95 m envelope, roof at about 912.22 m, light metal cap, darker edge and separate entrance. Its purpose is unknown. |

The proposed doors, gutters, downpipes, sills, weathering and utility equipment are original geometry and procedurally generated materials. No photograph, artwork or map tile was pasted on a building. The concrete landings stop at the buildings. The original grass outside them and the outstanding wider access paving remain visible. This is a visual study of structures, with no change to road width, collision, manual overrides, shoulder, terrain or wing transfer.

## Correcting HAKONE SKYLINE

The old lettering used rectangular images mapped onto sloping panels. A vertical image axis sheared the letters and the word baselines changed angle at the knees of the gable. The [operator photograph](https://siz-road.or.jp/img/top_cate1.jpg) and [opposite approach](https://fuji3po.com/gotemba/img/nagao1.jpg) show two pale runs on the lower fascia with a gap under the ridge.

The [new inscription](../integrations/toll_lettering.py) places each capital in an orthonormal frame. Each word follows one straight fascia on each approach. There are 26 raised outlines, with counters open in A and O. The nominal capital height is 420 mm, spacing is 380 mm and relief is 35 mm. These are modelling choices. The letters, serifs and relief are original interpretations. The eight old face positions, underlying roof and existing atlas stay fixed.

## Cost and handoff

| Geometry | Before | Revision |
|---|---:|---:|
| Two Nagao buildings | 560 | 6,478 |
| Three Minami buildings | 492 | 6,076 |
| Hakone roof including its legend | 3,096 | 5,728 |

The total change is **+14,134 display triangles** and a shared 1024 × 1024 facade atlas. Remove the three original landmark groups only for a combined swap. For a single station, use the ordered cuts and original material residuals in `toll-neighbours/index.json`. Replace only Hakone’s roof when adding the inscription. Do not render the old lettering over it.

All five building meshes passed the original placement conversion. The nearest new part is 1.809 m from the through lane and 1.895 m from either paint study. The display terrain intersects the foundation skirts at 411 wall samples. The smallest separation between the tops of the landings and the terrain is 18.37 mm after float32 export. Combined driver and chase checks found zero blockages in 5,076 and 564 sampled sightlines. The visual overhead gaps remain 5.097 m and 4.508 m. They carry the uncertainty described in the [station study](TOLL_MODELS.md). A future native pass needs fresh slot and material checks, an independent comparison and a drive.

The private [camera test](../integrations/landmarks.py) also compared each building’s convex hull in local east and south against the 93 Build 43 replay camera lines in plan. The closest separation was 42.336 m at N2. Keep the original camera and collision assumptions with this result.

## Replay

Keep the [source credits](../DATA_SOURCES.md) with all outputs. Use the original FY2019 LP Ground sheets 08MF7057 and 08NF0105 to replay the optional fit. The checked-in register suffices for the modeller. The [Build 43 parent and toll models](TOLL_MODELS.md) must already be present to produce the linked comparisons.

```powershell
uv run --frozen python -m integrations.toll_neighbours_survey --out .work/reviews/toll-buildings/survey/replayed.json --plot .work/reviews/toll-buildings/survey/roofs.png
uv run --frozen python -m integrations.toll_neighbours
uv run --frozen python -m pytest tests/test_toll_neighbours.py tests/test_toll_neighbours_survey.py tests/test_toll_lettering.py -q
node --test site/toll-neighbours.test.mjs site/civil-study.test.mjs site/toll-booths.test.mjs
```

The [generator](../integrations/toll_neighbours.py) produces one building-only and one combined GLB per station under `build/skyline/toll-neighbours/`. Combined files include all gate components and the surrounding buildings. Coordinates are Build 43 local east, up and south in metres. The separate ground, paving and kerb layers are visible in the dashboard. The applied frame, source hashes, cuts, triangle counts and check results accompany the meshes under `site/generated/projects/skyline/toll-neighbours/`.

## Native building pass · 4.CE.012

The [Python adapter](../integrations/toll_neighbours_native.py) and [renderer fragment](../integrations/TollNeighbours.cs) run after the registered station pass on a disposable copy. The preview and the earlier station package remain reproducible. The combined scenery job takes the new models from the registered preview and stages five files in its own render directory. The renderer reads the revised façade material from three new 1,024 px BC1 textures with 11 mip levels. The station atlas stays unchanged.

| Zero-based slot | Replacement | Old triangles | New triangles | New vertices |
|---|---|---:|---:|---:|
| 22 | Nagao office | 108 | 4,124 | 8,432 |
| 23 | Smaller gable | 292 | 2,354 | 4,878 |
| 24 | Three Minami buildings | 652 | 6,076 | 12,640 |
| 35 | Stations with new Hakone fascia | 20,628 | 23,260 | 50,616 |

The adapter checks the original strips and all 39 material bindings before replacing the three building slots and only the original 6,192 vertices and 3,096 triangles at the beginning of the station strip. The new roof including lettering costs 5,728 triangles. In total this adds 14,134 triangles and takes the object section from 218,157 to 232,291. Neither the Minami canopy nor the shared station finish changes. Read the staged manifest again before adapting the private source. Verify the final receipt before projecting the four changed entries back to the earlier station checks with `restore_view`. The independent package comparison must retain the real totals.

The local managed replay exercised 5,082 strips through the original wrap and strip passes. Its building and station counts matched the adapter. The 12 [adapter tests](../tests/test_toll_neighbours_native.py) include stale inputs, reordered materials, changed counts and preservation of unrelated report fields. Forward and reverse drive checks for lettering and flicker still matter. See the [Lake View parking review](LAKE_VIEW.md) for the separate crew fit.
