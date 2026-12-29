# Skyline right shoulder at 9,948 m

[Compare the profiles](../site/right-drop.html) or open `pass.html?project=skyline&layer=stage&m=9947.6` on the local dashboard. The survey ride flags guide 9,929–9,954 m, with a 20 m lead on either approach. It preserves the ordinary width and survey warnings. The shoulder notice is tied to this Skyline frame.

**Keep the original physics.** The model probably drops too soon. The estimated pavement rim remains uncertain, and no independent ground control fixes the position of the lip. The warning is part of the viewer. It adds no objects to the stage.

## Read-only reproduction

From the repository root, substitute the matching prepared Skyline stage directory for `STAGE`.

```powershell
uv run --frozen python -m scripts.drop_review STAGE
uv run --frozen pytest -q tests/test_drop_review.py
node --test site/pass.test.mjs
```

The diagnostic prints JSON. It checks the collision file, source archive, station mapping and local rim position before reporting a result. It uses the prepared stage's `stage.json` and `collision.glb`, the existing `data/processed/skyline/road.npz` and the original `data/raw/2019/LP/Ground/08/MF/91/08MF9150.zip`. It performs no download and writes no stage files. The evidence page is a fixed summary of this particular control. Recheck both the summary and viewer bounds if the geometry changes.

## What changes the result

The cross-section lies at guide 9,947.6 m, near easting 44,295.16 m and northing −88,642.38 m in EPSG:6676. The calculation uses raw survey heights and measures outward from the modelled right pavement rim. Positive offset points right in the forward direction. Height is relative to the rim, so a fall is negative. Collision is sampled every millimetre. Survey precision is coarser.

| Source | Outward offset at 10 cm fall | Height 15 cm out |
| --- | ---: | ---: |
| Existing collision | 3.1 cm | −48.6 cm |
| Airborne strip 58 | 17.5 cm | −7.7 cm |
| Airborne strip 59 | 27.3 cm | −1.6 cm |
| Strip 58 in the midpoint trial | 21.0 cm | −5.3 cm |
| Strip 59 in the midpoint trial | 25.7 cm | −3.7 cm |

One collision triangle links the pavement rim to a terrain vertex 81.7 cm out and 2.641 m down. With no intermediate vertex to preserve the shallow part of the shoulder, the resulting straight slope exaggerates the drop close to the lane. The comparison concerns ground height. See [wheel contact](WHEEL_CONTACT.md) for the separate tyre-envelope test.

Both strips come from the same airborne survey. A robust translation fit uses class 2 returns on the road and opposite bank, between 0.9 and 18 m **inboard** of the right rim and within 15 m along the guide. It excludes the disputed shoulder. Matching local planes in both directions suggests that strip 59 is about 7.0 cm farther back, 3.1 cm farther right and 2.0 cm higher than strip 58. The midpoint trial moves each strip halfway toward the other in memory. The JSON also shows the sensitivity to using either strip as the reference.

Each descending profile starts at the same modelled rim. The fit uses a 2.5 m window along the road, ground points out to 1.45 m, seven knots and a robust loss with 6 cm scale. In the midpoint trial 43 points from one flight and 23 from the other support the fits. A forced common rim and descending shape can miss short channels, an overhang or a raised lip. Agreement between fits does not resolve those possibilities.

From guide 9,939 to 9,949 m the 1,510 returns between 35 cm inboard and 1.8 m outboard include none more than 30 cm above the nearby rim. This cannot establish the absence of a guardrail. The original Virtual Shizuoka inventory has no mobile hit in this sheet. A registered vehicle survey or measured cross-sections remain the strongest next evidence. See the [mobile coverage review](MMS.md).

Source · Shizuoka Prefecture via AIGID, [Virtual Shizuoka FY2019 LP Ground 08MF9150](https://registry.opendata.aws/virtual_shizuoka/), fitted and plotted by Touge under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Guide © [OpenStreetMap contributors](https://www.openstreetmap.org/copyright).

## Check both sides of a prepared road

Use a compact stage that retains its road registration, reviewed collision, ground and paint surfaces. Supply the private manifest path as `$manifest`. Check a short interior interval in guide metres. The second example crosses the opposite shoulder at the Hakone exit.

```powershell
uv run --offline --frozen python -B -m scripts.shoulder_seams $manifest --guide 9929 9954 --side right
uv run --offline --frozen python -B -m scripts.shoulder_seams $manifest --guide 772 800 --side left --inboard 0.7 --outboard 1.8
uv run --offline --frozen pytest -q tests/test_shoulder_seams.py
```

The default window covers 55 cm inboard to 1.25 m outboard of the physical pavement rim. The same footprint is applied to each surface. An edge crossing the frame can have its neighbour outside the test area. Keep surrounding triangles to pair it. Projected coverage and overlap, triangle orientation and exact 3D edge pairs are separate checks. Slopes with an upward normal component below 0.3 remain in the test. A vertical height query can miss them. The read-only command writes JSON to standard output and exits unsuccessfully on a defect or unregistered files.

### Build 43 observations

| Local window | Collision edges checked | Collision rim joins | Display edges checked | Display rim joins |
| --- | ---: | ---: | ---: | ---: |
| Shakushi right | 2,060 | 126 | 930 | 32 |
| Hakone exit left | 3,808 | 145 | 2,825 | 25 |

All joins paired before and after reproducing the builder's single-precision centimetre placement. There was no missing area. Removing one triangle in an isolated Shakushi test left 0.0781 m² uncovered. Moving that triangle up by 3 cm kept the plan covered but left six unmatched edges. Reversing the triangle revealed one flipped face and three direction errors.

The [visibility study](http://127.0.0.1:8711/right-drop.html#bank) uses the preview at guide 9,947.6 m. The little ground fan outside the compact rim is about 1.5 cm wide. The visible slope falls about 73° just beyond it. Four low views lost sight of the bank between 15 and 20 mm outside the rim. The overhead view could see all the sampled offsets through 1 m. The sightlines include the local surface and markers and omit plant instances. At 15 cm outside the rim the prepared display is 44.4 cm lower and the collision surface 48.6 cm lower. The original two airborne fits above still suggest a much gentler lip.

This audit ends at the prepared surfaces. The exporter makes additional material cuts along the road. A driver still needs to check for daylight and broken shading at the edge. None of these results establishes the actual ground profile or the true width.


Five more Build 43 intervals passed with default widths. From north to south these were Kojiri (4,947–4,975 m left), the middle join (7,895–7,906 m right), two drainage approaches (12,200–12,222 m left and 12,813–12,833 m left) and the southern toll (12,879–12,912 m right). Across the seven local checks, 845 collision rim joins and 169 compact display rim joins matched. These are selected windows. The separate full mesh check covers interior edge pairing before export.
