# Compare an offline drive with a prepared build

[Open the local screenshot viewer](http://127.0.0.1:8711/drive.html) · [Roadside evidence](http://127.0.0.1:8711/roadside.html) · [Section notes](SECTIONS.md)

Use the left and right arrow keys or select a thumbnail. Select an area of the image to inspect it at full size. The two tracks compare the driven package with the newly prepared forward stage in the same survey frame. Hover over a segment for its extent and any visual offset. The orange mark estimates where the car was. The camera can see much farther along the road.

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
| Pilot 04 prepared | 408.05 m of 561.67 m (72.7%) | 37.52 m |

The seven remaining openings, rounded to a tenth of a metre from the timing start, are 0–22.0, 86.7–105.1, 147.5–156.2, 210.7–241.8, 324.4–361.9, 419.1–425.6 and 434.2–463.7 m. Preserve real openings. Look for registered roadside evidence before extending them. The next drive can check appearance, while georeferenced field evidence is needed to validate the locations.
