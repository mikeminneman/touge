# Following rainwater across Skyline

The **runoff study** asks where rain on this particular road could travel. During a shower, compare the side taking runoff with the higher side of the same bend. A thin wet layer changes the shine of the lane. Only a few geometric depressions give a sharper reflection. As the sky opens, broad reflections fade before the dark damp patches disappear.

This local renderer option uses the original Detailed road surface. No vertex, triangle, elevation, colour texture, road marking, grip or game file changes. All results are potential flow on a reconstructed surface. Neither rainfall rates nor the capacity and condition of drains have been observed here.

## Why test the downhill side

Bandai Namco describes Project CARS 2 LiveTrack 3.0 as modelling how water collects downhill and sections in sun or shade dry at different rates. [Project CARS 2 FAQ](https://www.bandainamcoent.com/news/project-cars-2-faq). Slightly Mad Studios also describes the effects of successive car passes on a drying track. [Creating Living Tracks in Project CARS 2](https://news.xbox.com/en-us/2017/09/22/project-cars-2-available-now-xbox-one/).

Polyphony Digital describes low-lying puddles and tyres clearing the racing line in Gran Turismo 7. [Weather and track conditions](https://www.gran-turismo.com/us/products/gt7/). The road surface simulation is coupled to the cars in that game. [GT7 State of Play](https://www.gran-turismo.com/sg/news/00_1796083.html).

For Skyline, the vehicle is a camera and no previous tyre paths are recorded. The repeatable signal is elevation relative to open edges and lower neighbours. The existing [shower](SKY_CYCLE.md) accounts for shelter from sunlight during drying. The new option uses local drainage to vary the porous asphalt response and reflected sky together. It retains the [asphalt finish](SKY_ASPHALT.md) and the distinction between paint and asphalt described by [Sébastien Lagarde](https://seblagarde.wordpress.com/2013/03/19/water-drop-3a-physically-based-wet-surfaces/).

## Geometry and spill test

The offline pass works in local east, north and up metres in V9 frame `a4d5ebe7fbf8424ccc68`. Only identical float32 triples share a node. Every slot from the road, white lining, apron, gutter, ochre flank, vermilion panel and edge asphalt contributes to the drainage graph. Omitting the coloured panels alone would expose 8,262 artificial outlet edges.

| Check | V9 result |
| --- | ---: |
| Projected triangle area across the seven slots | 108,998.374 m² |
| Triangles | 1,142,802 |
| Vertex records | 978,847 |
| Unique points | 617,745 |
| Points shared across materials | 280,800 |
| White points also shared with another material | 212,038 |
| Edges between materials | 279,509 |
| Edges shared across tiles | 4,500 |
| Points on open boundaries | 96,264 |

One slot 11 triangle has two coincident corners near timed 12,564.61 m in cell `22_-63`. The resulting edge appears four times. The collapsed triangle contributes zero rain catchment and its zero-length edge has no drop. This pre-existing display anomaly remains visible in the receipt. The graph keeps differing heights at the same east and north coordinates distinct.

A priority queue starts at every open boundary point, including holes and both ends. Each interior node receives the lowest possible spill elevation along a connected path to an outlet. A broad gradient or crossfall alone cannot produce a closed pool. This test found 64 connected depressions with 400 nodes more than 0.1 mm below spill height. This threshold suppresses floating-point noise. It does not describe survey precision.

For a geometric upper estimate, clip each incident triangle against the horizontal spill plane minus 2 mm and sum the projected areas. This yields about 31.19 m², including 20.84 m² on aprons, 9.21 m² on edges, 0.97 m² on the main asphalt and 0.17 m² on gutters. Some of the largest lows are beneath booths. For the actual display, hold any group with a sheltered node, cap the apparent head to 8 mm above the lowest point and keep the adjoining dry corners signed for interpolation. Across the final two-byte samples, 106 nodes have positive apparent depth. Approximately 2.72 m² exceed 2 mm in the encoded field, all on the edge material. Do not infer a real pond depth from these numbers.

## From falling rain to reflected light

- Give each corner one third of its triangle's horizontal catchment. Exclude direct rainfall at 6,472 points beneath the registered structural surfaces, using vertical intersection at heights from 4 cm to 18 m over the receiver.
- Split each node's incoming contribution between strictly lower neighbours by grade. The minimum distance for weighting is 35 mm, with grade capped at 36% to limit influence from narrow clipped triangles and steep channel edges. Open nodes discharge immediately. Check that the terminal sum equals the total exposed input.
- Integrate the flux times horizontal length and flux times height drop at both ends of each edge. Average these terms and the contributing area with a 0.52 m standard deviation over a global 25 cm lattice. The filter has full support across each 128 m page. It only filters the optical signal.
- Let Q be smoothed flux times length per unit area. Let S be the flux-weighted grade. Use the cube root of `Q / max(S, 0.01)` as a relative film potential. Its 5th, median and 95th percentile values were 2.82, 5.60 and 10.81. A logarithmic display curve around 5.5 limits highlights. These are visual calibration choices.
- The first byte holds the film weight, with 128 neutral at an untreated material. The second maps −56 to +8 mm of signed head onto 0–255. Only the existing main asphalt, white paint and asphalt edge receive these values. The white material retains its lower specular response. Surface and mirror read the same interpolated signal with no additional sampler.
- Wet shading follows the existing seekable 64 s cycle. The visible pocket contracts while the film drains. Stronger pooling flattens the reflection normal and reduces distortion. Any smoothness is a visual approximation. Neither the mirror nor the rainfall pass advances a new fluid simulation.

## Inspection

Use the driver at 1.4 m height and −1.45 m lateral offset. Compare the same pose with runoff off and on under a shower. Try phases 15, 27 and 40 with mirror enabled. The following cameras use timed metres and relative angles in degrees. Static rays through the registered triangle mesh were clear to the sampled points before the separate foliage and character passes.

| Timed m | Yaw | Pitch | Inspect |
| ---: | ---: | ---: | --- |
| 1,667 | 38 | −9 | Right shoulder and the higher opposite side |
| 2,492 | 38 | −10 | Low right edge |
| 3,994 | −19 | −11 | Left drainage channel |
| 7,026 | −23 | −12 | Left edge on the S bends |
| 8,968 | 32 | −8 | Shared asphalt and edge depression |
| 8,971 | 44 | −10 | Closer view of the same low point |
| 9,537 | −19 | −12 | Left gutter and crossfall |

Also compare the shelter transition approaching Hakone at 489 m. The geometric low on the Minami apron at 12,684 m was largely shielded by the station in the overhead and driver checks. The apron is excluded from the new surface shader.

## Paired visual checks

The first comparison, `runoff1`, tested 12 poses at 1,002 × 564 pixels. Each pair held draw counts, triangles, tufts and plant counts constant. The 12 dry pairs matched exactly in decoded RGB. The percentages below count any pixel with a change in one or more channels. The final column averages absolute differences over every pixel and channel, in 8-bit levels.

| Conditions | Pixels changed | Mean difference |
| --- | ---: | ---: |
| Shower with mirror | 28.38% | 0.53 |
| Clearing rain with mirror | 31.84% | 0.74 |
| Dry | 0% | 0 |
| Shower without mirror | 27.52% | 0.46 |

In the clearing rain at 1,667 m the lower right edge reflects the trees more clearly and the opposite lane loses some sheen. At 489 m the reflected sky falls away under the canopy. At 12,684 m, the main lane takes on the wet reflection but the original apron stays pale and matte. The stronger difference between the two surfaces prompted a separate test.

## Optional wet aprons

The [apron shader](../site/sky-apron.mjs) gives the existing slot 7 material a broad, rough sky reflection during rain. That material covers 4,901.55 m² in plan across the Hakone approach, Kojiri junction, 10,710 m pull-off and Minami approach. The two [fitted roof footprints](TOLL_SURVEY.md) attenuate direct wetting. The first 1.35 m inward from the roof edge allows a gradual transition for windblown rain. This distance and the optical response are illustrative. No captured image is projected onto those surfaces.

The independently gated parking studies receive the same treatment only where their survey masks already contribute to visible pavement on slots 1 and 12. The [Mikuni study](SKY_MIKUNI.md) uses the two existing bay polygons, protected central island, soft margin and distance fade. The two station masks use their original 10 cm samples and the two analytic Minami paint strips. Mikuni takes exclusive ownership of the shared sampler while active. With all survey masks off, the original slot 7 treatment still works. No new texture or rain or mirror pass is required.

Check Mikuni at 6,880 m with yaw 66° and pitch −10°, then at 6,945 m with yaw 67° and pitch −11°. Check the right edge after the Minami barrier at 12,684 m and the canopy transition at 489 m. The original shader remains active on the running lane. Dry, mist, unmarked ground outside the masks and distant views keep their existing response.

### Apron comparison

In the private `apron1` set, each of nine cameras compared `wetAprons=0` and `wetAprons=1` under four conditions. All 36 pairs retained the same reported draws, triangles, plants, tuft counts and mirror mode. The comparison used decoded RGB values and the same two measures as `runoff1`. It did not time the fragment shader.

| Conditions | Pixels changed | Mean difference |
| --- | ---: | ---: |
| Shower | 13.17% | 1.52 |
| Clearing rain | 13.19% | 1.47 |
| Dry | 0% | 0 |
| Shower with station paving off | 12.64% | 1.49 |

Every dry pair matched exactly, as did all pairs at 8,340, 8,968 and 13,150 m. At 489 m, the surface stays lighter beneath the canopy. At the 4,720 m junction the wet patch helps separate painted markings from paving. The Mikuni masks at 6,880 and 6,945 m affected 16.3% and 15.6% of their respective shower frames. Switching the station paving off at Mikuni made no pixel difference in either shader configuration. The broad pull-off at 10,710 m showed the largest change, covering 41.2% of the frame. The affected pixels darkened by an average of 16.9 levels.

At the Minami exit, 16.9% of the shower frame and 17.1% of the clearing frame changed. The apron retained a softer reflection than the running lane, with a less abrupt change across their boundary. Turning off the station mask reduced the shower effect to 12.2%. These are static presets. In the [moving shower](SKY_FRONT.md) the film drains first, so the same area can appear dark for several minutes after the reflection retreats.

## Reproduce privately

Use a new label. The generation step reads the fixed V9 manifest and four optional wall studies, verifies their packets and checks the paved and shelter sections byte for byte. It writes only to `.work/skyline/lab/drainage/<label>`.

```powershell
.work/tools/uv.exe run --frozen python -m integrations.sky_runoff replay01
.work/tools/uv.exe run --frozen python -m pytest -q tests/test_sky_runoff.py
$env:TOUGE_RUNOFF_REPLAY='.work/skyline/lab/drainage/replay01'
node --test site/sky-runoff.test.mjs site/sky-lab.test.mjs site/sky-mirror.test.mjs
```

Two independent runs generated the same manifest `1b2712d7…` and compressed packet `55767b4c…`. The replay checks 145 base cells and eight alternative cells. Six are from the original four wall studies. Two more in `25_-66` come from the bench and terrace studies. Both alternatives must have the same original, cell ID, paved and shelter geometry bytes as the registered base. Both runoff bytes agree for all repeats of the 576,696 rendered positions across the 153 cells.

The 884,659-byte packet expands to 1,853,042 bytes. A small vertex buffer is attached lazily to each loaded nearby cell and freed with that cell. The actual cell record determines offsets even where a replacement wall adds terrain vertices. These checks alone do not establish GPU cost, visual correctness or performance in ACR.
