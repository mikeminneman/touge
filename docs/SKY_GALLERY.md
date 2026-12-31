# Skyline shoulder gallery

The [local gallery](http://127.0.0.1:8711/sky-review.html) compares the same driving position on both shoulders. Drag the divider across the image or use the comparison button to see a whole frame. The route strip has a left row above a right row. Left and right arrows step 50 m. Up and down switch shoulders. The location, side and comparison survive a page reload.

## Current paired sweep

[Dry vs storm at 4.4 km](http://127.0.0.1:8711/sky-review.html?pass=latest#4400-R) shows Ridge drive and Moving storm at the same station. Choose [V9 vs dry](http://127.0.0.1:8711/sky-review.html?pass=ridge#8340-L) or [V9 vs storm](http://127.0.0.1:8711/sky-review.html?pass=rainy#11450-L) for the respective original view. The earlier [weather comparison](http://127.0.0.1:8711/sky-review.html?pass=weather#11450-L) keeps its original settings.

The [capture ledger](SKY_PAIR.md) covers all 544 positions. It records a second storm exposure for both halves at 1,300 m right. The archive control there differed in one 8 × 8 block on the first pass. At that camera the two storm images matched exactly. All selected V9 images match the historical control files. The gallery remains usable with the original captures alone. When the ledger names a repeat, the loader requires one canonical camera, a distinct repeat run, the original run identity, a changed control and both selected image hashes. A malformed record leaves the earlier comparisons available.

Use **Explore July at 16:30 JST in 3D** on a current pair to inspect the bend under the [afternoon sun](SKY_JULY.md). That link carries the timed position, shoulder angle, pitch, eye height, lateral offset, 94° field of view and seven-second daylight phase into the live scene. The July rendering is separate from the two archived renders.

## Choosing a comparison

Each optional button appears only after its full sweep is available. Every pass has its own V9 reference at the same camera. This lets a wet road, the sky and the slope beyond a bend change together without mixing captures from different sessions.

| View | What to check |
|---|---|
| [Tour at 10,200 m left](http://127.0.0.1:8711/sky-review.html?pass=tour#10200-L) | The daylight drive at 7 seconds. Look at the hedge line, its contact with the verge and the distant ridge. |
| [Storm at 10,200 m left](http://127.0.0.1:8711/sky-review.html?pass=storm#10200-L) | A still at 10 seconds in the weather cycle. Compare the road sheen and the readability of markings and distant trees. |
| [Daylight](http://127.0.0.1:8711/sky-review.html?pass=drive#10200-L) | The earlier combined daylight treatment. Its settings remain fixed. |
| [Planting](http://127.0.0.1:8711/sky-review.html?pass=sectors#10200-L) | Section additions alone. |
| [Distant terrain](http://127.0.0.1:8711/sky-review.html?pass=horizon#10200-L), [Visible terrain](http://127.0.0.1:8711/sky-review.html?pass=horizon2#10200-L), [Wider horizon](http://127.0.0.1:8711/sky-review.html?pass=horizon3#10200-L) | The three previous horizon experiments. |
| [First trial](http://127.0.0.1:8711/sky-review.html#10200-L) | The original review, including its priority flags and their reasons. |

**Explore this view in 3D** opens the same angle in the current local viewer. The driver comparisons specify their recorded settings and time explicitly, with the split set to V9 on the left. Captured images remain the visual record if browser or viewer code changes. The original notes and gap measurements retain their earlier scope on every pass. **Next change** skips identical JPEG files. A changed file alone does not establish a visual improvement.

## Interpreting the counts

* A camera samples each side every 50 timed metres, from 0 through 13,550 m. The final interval ends at 13,596.883 m. There are 272 positions, 544 pairs and 1,088 images per run before deduplication.
* Cameras use 982 × 552 pixels, a 94° horizontal field of view, 1.4 m eye height and a lateral offset of −1.45 m. The two shoulders use yaw −31° and +31°, each at −7° pitch. The drive guide coordinate must match the first sweep exactly.
* Each Tour or Storm pair records the change in submitted plants. It equals the section additions plus up to 54 crest trees and up to 192 distant trees. The far trees are existing plants drawn at extended range. New branch meshes, rolled grass and tufts refine existing plants and do not increment the population. A submitted plant may be hidden behind another plant or terrain.
* The reference has none of these additions. The two views retain the same original cohort. Counts by grass, shrub and tree must sum correctly for each cohort in each view. The extra tree count must account for the crest and distant trees.
* The pictures are static WebGL previews. The optional thicket comparison is off. Motion, frame pacing and the appearance in the game need separate checks.

## First matched Tour and Storm captures

All 2,176 JPEGs passed the recorded hash and image-size checks. Each of the 544 Tour references matched its Storm counterpart byte for byte. Every trial image differed between weather settings. Plant populations, grass, shrub and tree counts, section additions, crests, extended trees, tufts, rolled blades and alternate branches matched at all 544 addresses. Extended trees were submitted in 77 views, with a peak of 192 in one frame. Each guide position matched the original sweep. These checks establish registration. They do not rate visual quality.

| Local run | SHA-256 of the complete report |
|---|---|
| `tour01gallery` | `333b63907018c7459214301bce3041a30ed3578dcb301bfaaeb54e29cbff6eeb` |
| `storm01gallery` | `ebe1ca91741bf62613a87613fc6bae147eb81c2ccd6eb1df8d58920db6cfabf3` |

## Moving check at the verge

The private `motion/fast-verges` comparison used the previous daylight ride as its control, with the new Sprays selection, shoulder treatment, atlas edge guard and second distant woodland layer in the trial. This is a different comparison from the V9 stills. The 12 short runs each contain 19 camera positions, at a simulated 100 km/h with a 1/60 s step. All 228 paired positions retained identical submitted plant, level-of-detail and triangle counts. The 456 first-draw repeats, 456 settled repeats and both sets of 24 split comparisons matched. These camera steps measure appearance and do not establish real-time performance.

There were 74 local effect warnings. No other warning category fired. The largest difference tracked an upper-left bamboo clump at [2,700 m](http://127.0.0.1:8711/sky-review.html?pass=tour#2700-L). Between 2,703.24 and 2,704.17 m, the nearest clump passed left out of the test area, exposing two others behind it. The static CPU projection kept all three on their nearest mesh at about 6–9 m from the eye. The thumbnail pair at the peak shows the lane and roadside markers still clear. The projection isolates the hedge shapes and omits wind, scene depth and texture filtering. The warning stays recorded. These short clips do not cover every bend.

## Reproduce locally

The sweep script uses the local V9, vegetation, horizon and surface data and a local Chrome session. For the two existing captures run only the last command. For new captures choose fresh lowercase run names and update the corresponding flags. An optional eight-camera smoke test takes `--smoke` after the scene and produces `sample.json`. A gallery needs a complete `report.json`.

```powershell
node scripts/sky_sweep.mjs tour-check tour --smoke
node scripts/sky_sweep.mjs tour01gallery tour
node scripts/sky_sweep.mjs storm01gallery storm
uv run --frozen python -m scripts.sky_review --horizon horizon01 --horizon2 horizon02 --horizon3 horizon03 --sectors sections03 --drive drive01 --tour tour01gallery --storm storm01gallery
```

Reports, source digests, the exact query and both sets of original frames stay in `.work/skyline/lab/<name>/`. The earlier runs are `sweep`, `horizon01`, `horizon02`, `horizon03`, `sections03` and `drive01`. The six section reviews live under `.work/skyline/lab/sectors/`. When updating an existing gallery, the compiler finds omitted runs by their recorded report hashes. If an earlier report is missing or changed, the previous index stays intact.

The compiler checks the scene inputs, exact phase and camera registration, both frame populations and each JPEG digest. Images are stored under their hashes in `site/generated/projects/skyline/sky-review/`. The index is replaced after the complete run succeeds. Keep captures, data and generated files private.

## Replaying a version

The sweep starts with a fixed copy of viewer sources for that run. It records the individual source hashes. The gallery checks the data registrations without requiring current JavaScript files to have the original hashes. For a deliberately revised scene, compare `site/sky-scenes.mjs` and `scripts/sky_sweep.mjs` with the frozen query tables in `scripts/sky_review.py` and `site/sky-review.mjs`. Preserve the old pass and its comparison link when introducing a new version.

| Frozen scene | SHA-256 of UTF-8 query, excluding the leading question mark |
|---|---|
| Tour, 7 s | `e50e7881cd191a3d609a0f75f9ee3724202f36abe9d4cc2dedc22323c958d293` |
| Storm, 10 s | `fe7f2177f22580d14360ad62124e93c5e95df1c6043aaa98324246393b353fd7` |

```powershell
uv run --frozen pytest -q tests/test_sky_review.py
node --test site/sky-review.test.mjs site/sky-scenes.test.mjs
```

## Compare the two weather passes directly

[Dry vs storm at Lake Ashi](http://127.0.0.1:8711/sky-review.html?pass=weather#11450-L) puts the daylight candidate on the left and the storm candidate on the right. The button appears only if all 544 pairs have matching V9 references and matching counts for the additional plants, crest and distant trees. The gallery reuses the registered images. At the two clock settings both the wind and rainfall differ. The storm reaches different parts of the road at different times. Use the separate 3D links to inspect each exposure or drag the divider to compare. These fixed snapshots retain their own settings even as the live presets evolve.
