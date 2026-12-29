# Compare an offline drive with a prepared build

[Compare both drives](http://127.0.0.1:8711/stage.html?view=drives&shot=5) · [Open the original gallery](http://127.0.0.1:8711/drive.html) · [Roadside evidence](http://127.0.0.1:8711/roadside.html) · [Section notes](SECTIONS.md)

Use the left and right arrow keys or select a thumbnail. Select an area of the image to inspect it at full size. The original gallery compares the first recorded drive with the next archived drive or the latest prepared build in the same survey frame. Hover over a segment for its extent and any visual offset. The orange mark estimates where the car was. The camera can see much farther along the road.

## Preserve a baseline

Before regenerating, keep the matching private prepared stage directory, its build report, the installation receipt and the following files under an ignored review folder. Keep all captures and any filenames identifying the driver out of version control.

```powershell
$baseline = ".work/reviews/drive03"
New-Item -ItemType Directory -Path $baseline -ErrorAction Stop
Copy-Item site/generated/roadside-review.json,site/generated/scenery.geojson,site/generated/width.json,site/generated/generation.json -Destination $baseline
Copy-Item data/processed/hakone/mesh.npz -Destination $baseline
```

Use a fresh folder for each drive. Make a private `selection.json` with an ID like `drive03`, a display `title`, the `project` from the prepared stage ID, the survey `frame` from width.json and the ordered `shots` array. Each shot needs a local JPG or PNG `file`, lowercase `sha256`, display `timer`, review `note` and optional `timed_m` in metres along the timed midpoint. Use null where position is unreliable. Set `$prepared03` to the original prepared directory containing stage.json.

```powershell
uv run --frozen python scripts/drive_review.py .work/reviews/drive03/selection.json .work/reviews/drive03 $prepared03
```

The importer checks capture hashes, project, frame, scenery digest, midpoint length and timing limits. Only the selected copies and review fields go to the loopback dashboard. The original captures are unchanged. After the next private build, refresh [the prepared report](IMPORT.md#roadside-and-regional-inputs). The drive page draws a comparison only when the frame, side and timed length agree and the span profile has changed.

## Drive 03 observations

All 16 captures came from the third private forward build. At 1920 × 1080 the white HUD progress pointer was read against a bar from approximately x = 610 to 1310 pixels. Ignore the red comparison marker. The result is an estimate for finding a survey interval. It cannot establish where a guardrail should start or stop.

| HUD | Observation | Follow-up |
| --- | --- | --- |
| Start | The concrete lip has a stepped upper edge. | Check the revised decorative trim from the car. |
| 8.533–22.184 s | Long stretches of the outside verge look exposed. Frame 5 at 15.717 s also shows a stretched road pattern across the hill. | Compare the seven remaining gaps and inspect the new satellite colour at the same bend. |
| 31.834 s | Four cables are visible near split two. | Check transitions between measured and inferred runs and the ground under the lower cable. |
| 43–48 s | The car goes off the right side near the finish. A dark band cuts across the view. | Check the survey boundary, terrain visibility and culling separately. The rails have no collision. |
| Finish | The HUD shows 54.342 s and a 13 s penalty indicator. | Keep these as displayed. No adjusted time was calculated. |

No frame establishes lake visibility or a change of photographic season. The private report exposed the Wales host material on the distant mesh. See the [diagnosis and adapter](HORIZON.md) and [source selection](SATELLITE.md).

## How coverage is counted

Map survey station to distance on the prepared road midpoint, clip placed right-side rail segments to the timing gates and merge overlaps. Include open lengths at both ends. A manually replaced rail without registered station limits remains uncounted and its ID is reported. The prepared view distinguishes weaker continuations by hatching. This is placement coverage, independent of visibility or collision.

| Forward timed section | Right-side rail | Longest opening |
| --- | --- | --- |
| Drive 03 | 114.08 m of 561.67 m (20.3%) | 139.24 m |
| Drive 04 | 408.05 m of 561.67 m (72.7%) | 37.52 m |

The seven remaining openings, rounded to a tenth of a metre from the timing start, are 0–22.0, 86.7–105.1, 147.5–156.2, 210.7–241.8, 324.4–361.9, 419.1–425.6 and 434.2–463.7 m. Preserve real openings. Look for registered roadside evidence before extending them. The next drive can check appearance, while georeferenced field evidence is needed to validate the locations.

## Drive 04 observations

The finish clock reads **28.087 s**. The first 15 of 18 screenshots have usable HUD positions. Three show the stopped clock in the runoff. The driver completed the run. These captures alone do not settle which openings are real, or whether the glimpse between hills is Lake Ashi.

| Local comparison | What the frames show |
| --- | --- |
| [Start](http://127.0.0.1:8711/stage.html?view=drives&shot=1) | The wall toe follows a smoother grade. Repeating panels remain obvious. |
| [First cable](http://127.0.0.1:8711/stage.html?view=drives&shot=2) | Posts and four wires continue through the right foreground where the older run stopped. |
| [Left bend](http://127.0.0.1:8711/stage.html?view=drives&shot=3) | Stretched fields disappear from the facing slope. A large smooth green area replaces them. |
| [Ridge and straight](http://127.0.0.1:8711/stage.html?view=drives&shot=5) | Drive 03 at 20.668 s and Drive 04 at 11.935 s show a very similar hill and pair of trees, with the new cable extending along the verge. The view dips into deep shadow at right. |
| [Wall exit](http://127.0.0.1:8711/stage.html?view=match&shot=11) | Cable appears to enter a mound. [Turn the preview camera toward the terminal](http://127.0.0.1:8711/stage.html?m=350). |
| [Runoff](http://127.0.0.1:8711/stage.html?view=drives&shot=16) | Several wires kink in parallel. The clock has stopped. Compare by landmark only. |

### How green is the ridge?

At about 154 m timed, corresponding patches on the facing ridge in the original 1920 × 1080 captures give the figures below. Coordinates use the top left origin. Each rectangle is 278 × 45 px. Brightness is the median of 0.2126 R + 0.7152 G + 0.0722 B in encoded 8-bit display values. Subtract red from green per pixel before taking the median.

| Drive and frame | Upper left | Median R, G, B | Green minus red | Brightness | Brightness p05–p95 |
| --- | --- | --- | ---: | ---: | ---: |
| 03 / 06 | 495, 300 | 92, 99, 108 | 7 | 97.9 | 71.6–131.2 |
| 04 / 05 | 645, 300 | 87, 122, 120 | 35 | 114.8 | 105.1–125.6 |

For a rough exposure check, the sky patch from (1200,195) to (1500,270) changed from 121 to 118. Pavement from (540,600) to (720,675) changed from 61.1 to 60.1. Bounds exclude the last row and column. The sampled ridge grew brighter, greener and less varied. The camera moved, the scenes differ and the patches were chosen by eye. This is a local comparison of game renders. It cannot calibrate a real mountain or establish a universal grade.

### Environment art review

The [downhill recording at 4:36–51](https://www.youtube.com/watch?v=t8QqWWLHZyM&t=276s) shows chevrons, broken vegetation, a slate twin summit, a stained wall with a lighter cap and a fence. In a [second descent at 3:52](https://www.youtube.com/watch?v=ixwybNtUDGM&t=232s), a row of pale cable supports and an amber centre stripe lead toward that summit. An [overcast descent](https://www.youtube.com/watch?v=hai5xIM_NM0&t=203s) shows softer blue-green hills. The visible ground cover varies from leafy to ochre. Shooting dates and exact camera stations remain unverified.

1. Check a neutral ramp through the private material before baking colour compensation. Test low saturation and a restrained violet cast on sunlit mid-distance foliage. Hold detail in the already dark right hollow. Let haze reduce contrast on the last ridge. The [local trials](STAGE_PREVIEW.md) are design references only.
2. Break up the smooth grass-to-forest boundary with irregular low scrub and varied small crowns behind the cable. Keep measured clearings and verify sightlines. Check the fixed dark band separately for shadow and material transitions.
3. Repair the one buried terminal, then handle wire bends bay by bay. Test slender white reflectors, an amber centre stripe, weathered coping and fencing only where supported by evidence. Separate construction details from placement and collision.
4. For the next drive keep the hood camera, clear noon weather and the same car. Capture the start, outside of the first left, double summit, wall exit and runoff. Change one material family at a time.

### Guardrail geometry

The [repeatable check](STAGE_PREVIEW.md#repeat-the-review) sampled the exported cable edges at vertices and horizontal intervals up to 10 cm. Across 43 runs, 7,085 samples showed one buried end. At survey 539.76 m, about 361.88 m timed, the lowest edge starts 34.5 cm below the modelled bank. About 0.67 m of its length is buried. The top wire starts only 4.8 cm above the surface. The camera sees this from earlier on the road. All 241 support centres entered ground. Exposure varies from 14 cm to 1.23 m. Sampling can miss narrow extrema.

With supports fixed, the largest timed departures from a straight post-to-post chord were 4.74 cm vertically and 14.67 cm horizontally. A blanket replacement would bring 16 of 152 timed spans inside the provisional 25 cm pavement margin. The closest would pass at 18.7 cm. Test extra supports at bends and check each strand against both road and ground. Nothing in this review changed the installed geometry.

## Reading white lines at a fixed camera

In the [local drive log](http://127.0.0.1:8711/drive-check.html?m=250), choose **Start**, pick two available captures and expand **Compare paint brightness**. The samples use the parked Peugeot 306 Maxi bonnet view in Free Practice at clear midday. The vehicle is still at the start prompt. Keep the same camera, graphics settings and 1920 × 1080 output. Slide the divider to both extremes. All three mint tracks should follow white lines in both photos. Ignore the comparison if the camera or conditions differ. The gold tracks indicate the two asphalt samples.

- [The sample definition](../site/paint-check.mjs) holds every track fixed across captures. The 15 anchor rows come from manual inspection of the Build 24 start. Linear interpolation covers rows 457–625 inclusive. Each reading uses the median of 3–9 pixels inside a stripe or either lane. A missing line or dark patch stays in the calculation.
- The table shows median encoded luma, computed as 0.2126 R + 0.7152 G + 0.0722 B on decoded 8-bit sRGB values. The road value per row averages both asphalt samples. **Above road** gives the median paired difference for each capture. Round only for display. A row under 40 codes above the road warrants a look for misalignment or faded paint. That flag has no physical or safety interpretation.
- These measurements are specific to the local game captures. Lighting, compression, view angle and exposure can affect them. They cannot verify reflective paint, real dimensions, flicker or frame time. A human drive remains necessary.

For the crossing near 6,186 m, the [bank cross-sections](CABLE_DEPTH.md) stay tied to Build 31 even while comparing later drives. Check the reverse view of the selected build separately.
