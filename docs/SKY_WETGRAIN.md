# Wet asphalt and reflections

At 7,350 m looking right, the bright reflection in the middle distance draws more attention than the pavement texture near the driver. At 4,000 and 4,400 m the pavement already looks very dark. The optional `wetGrain` study keeps some of the visible stone variation and softens reflections only where the film is strong.

## Compare

Use the camera at each of those three timed distances with a lateral offset of −1.45 m, height 1.4 m, a 94° lens, yaw +31° toward the right shoulder and pitch −7°. Choose the moving shower at phase 10, wind 0.65 and runoff enabled. Match the camera, lens and weather across captures. Compare the original wet material and the study with reflections off first, then repeat with reflections on. A stationary frame can reveal an overly smooth surface. A moving pass can expose shimmering or repeated edges in the reflected guardrails.

Keep 4,800 m as a thin-film witness and 9,100 m as a strong-film witness. Check both shoulders. Also compare at the dry start and end of the weather cycle, under mist and on the shaded bank at 5,700 m. White paint should retain its original response. The same geometry, runoff and light settings are essential to this comparison.

## Implementation

In the candidate ground shader, apply `wetGrainPavement(pavementWeather)`. For the optional [reflection pass](SKY_MIRROR.md), apply `wetGrainMirror(fragment)` before compilation. Each wrapper declares one boolean uniform named `wetGrain`. Bind the same value in both programs on every draw. Its default is false. An unexpected shader layout or a second application raises an error.

- Only asphalt and asphalt edges in slots 2 and 11 participate. Dry, mist, paint, earth, water and parking surfaces keep their earlier branches. Neither wrapper changes a vertex, the number of samples or the rain clock.
- A damp patch retains a small contribution from the existing 6.7 and 37.8 cycles per metre noise fields. The grain is anchored to the same local east and north coordinates as the water film. Its extra contribution fades as the larger pixel footprint grows from 9 to 36 mm. For a fully damp surface, the signed change stays below 8.7% of the incoming colour. Existing light and shadow still determine that colour.
- Bright sky reflections lose at most 12% of their original blend weight. The reduction fades away when that weight falls below 0.045. This leaves the dark controls substantially unchanged.
- In the second pass the seven existing taps can spread by up to 18%. The contrast between the reflected image and the sky estimate controls attenuation up to 34% of the reflected difference. The original ray direction, intersection, edge rejection, depth and fade remain in force.
- The study fades out between 22 and 57 m and as a [survey-based pocket](SKY_RUNOFF.md) fills. A full pocket retains its original response. Both adjustments depend only on existing spatial and weather inputs. There is no new water depth, tyre interaction or physical wetness measurement.

## CPU evidence

The dry and storm galleries covered 186 matched views from 4,500 through 9,100 m in 50 m increments on both sides. All 744 source images matched their registered hashes. All 186 original reference pairs were identical. Camera registration, vegetation counts and terrain options agreed. The two treatments use different weather and wind, so their difference includes the full weather change.

A CPU depth buffer projected road slots 2 and 11 onto the gallery images. Images were sampled at half size using a 2 × 2 box average. The pavement mask was eroded by two of those pixels to exclude line and edge contamination. Fine contrast is the mean absolute difference from a Gaussian blur with a radius parameter σ of 0.9 pixel. This is an appearance check on compressed images. Projected terrain can still include foreground vegetation or rain.

| Camera range | Dry median luma | Storm median luma | Dry fine contrast | Storm fine contrast | Median ratio of fine contrast relative to luma |
| --- | ---: | ---: | ---: | ---: | ---: |
| Through 8 m | 58.42 | 36.87 | 1.21 | 0.69 | 0.95 |
| 8 to 20 m | 58.22 | 44.19 | 0.77 | 0.79 | 1.40 |

A second calculation used the original 982 × 552 projections and camera positions at 4,000, 4,400, 4,800, 5,700, 6,450, 6,800, 7,050, 7,350, 8,050, 8,450 and 9,100 m, both sides. It excluded a four-pixel perimeter and reused the route-dependent shower phase, noise fields, facet normals and estimated pixel footprints. For this sensitivity estimate, diffuse input was 0.73 times dry luma plus 3.6, the lighting factor was 0.74 and runoff was neutral. The estimate omits the second reflection pass, foreground occlusion and later grading. Luma is on a 0–255 scale.

| Range | Road samples | Median change in mean luma | Median mean absolute change |
| --- | ---: | ---: | ---: |
| Through 4 m | 2,134,637 | −0.05 | 0.83 |
| 4 to 8 m | 1,246,910 | −0.15 | 0.28 |
| 8 to 20 m | 366,099 | −1.39 | 1.39 |
| 20 to 57 m | 44,984 | −2.15 | 2.15 |

In the 8–20 m range, the estimated mean changes at 4,000, 4,400 and 7,350 m facing right were −0.32, −0.02 and −2.85 respectively.

## Matched render checks

The `grain1` capture set compares the original material, the study and the restored original at each of 15 positions with the mirror enabled, then disabled. All 30 restored originals were pixel-identical. Branches, tufts, submitted triangles and draw counts agreed within each triple. In the separate dry control, all six triples were identical with the option on and off. These are still frames. They do not measure motion or GPU time.

For the 10 right-facing custom poses, reproject the masks at the 1,002 × 564 capture dimensions. Apply a four-pixel inset to the projected asphalt to avoid paint and shoulder boundaries. Fine contrast here uses the full-resolution image. The following changes are measured with the mirror enabled unless marked otherwise.

| Timed metres | Through 4 m, luma change | Through 4 m, fine contrast | 8 to 20 m, luma change | 8 to 20 m, no mirror |
| --- | ---: | ---: | ---: | ---: |
| 4,000 | +0.03 | 0.539 → 0.568 | −0.63 | −0.40 |
| 4,400 | −0.18 | 0.547 → 0.571 | −0.10 | −0.09 |
| 7,350 | −0.34 | 0.550 → 0.587 | −3.50 | −3.12 |
| 11,450 | −0.24 | 0.540 → 0.580 | −4.19 | −3.22 |
| 12,650 | −0.37 | 0.487 → 0.531 | −2.56 | −3.64 |

The darker controls keep their previous overall exposure. Near aggregate is a little more legible. Most of the change in the strong reflection at 7,350 m comes from the first pass. The mirror can also soften a dark silhouette, which explains why the reflected view at 12,650 m loses less light than the material alone.

Run `node --test --test-concurrency=1 site/sky-wetgrain.test.mjs site/sky-mirror.test.mjs site/sky-apron.test.mjs site/sky-runoff.test.mjs site/sky-cycle.test.mjs`. The optional local runoff replay also needs `TOUGE_RUNOFF_REPLAY` set to the registered private growth folder. The tests check the original source after removal of the guarded statements, reject changed anchors and ensure texture reads and the coverage path are preserved.
