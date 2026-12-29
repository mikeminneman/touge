# Kojiri triangle rim

The small raised grass island before the turn towards the lake has a white border. The 20 cm orthophoto and bright airborne returns trace both legs. The mobile survey resolves the narrow facing stroke and the tip. It does not resolve all of the oblique stroke. The original triangular grass area and existing main-road fog line stay in place.

This review uses local metres forward and left in the rigid guide frame at 4,973 m. The origin is E43577.4003 N−85217.0223 in EPSG:6676. Heights are the original LAS elevations. The road mesh uses east, up and south metres relative to the stage origin. The [register](../routes/skyline.triangle-rim.toml) pins the project, guide frame, upstream access decision, source crop, orthophoto and face geometry. It includes the reviewed stroke centre and equivalent outline.

## Evidence and exclusions

- In the local guide frame the oblique segment starts at (−9.60, 3.20) and the legs meet near (−5.88, 8.16). The near end at (−4.405, 1.35) stays off the through stripe. The centre path is 13.18 m long and the estimated width is 14 cm. The outline uses the measured tip direction.
- There are 55 class 2 airborne returns in the stroke, including 32 above 1,300 intensity, distributed 9, 8 and 15 across flights 143–145. Generation rechecks both ground and bright counts in the registered junction crop.
- A local 4 cm grid starting at (−28, −12) preserves returns up to 45 mm above each cell minimum. Of 1,077 cells inside the stroke with two or more returns, 764 have mean RGB above 0.65 on the survey scale of 65,280. On the same grid, 496 of 1,148 orthophoto samples have mean RGB above 175 out of 255. Adjacent cells are correlated. These are descriptive counts, not independent measurements of width.
- Keep medium confidence. The first roughly 2.4 m of the oblique leg cannot retain five centimetres clearance near a previously held mobile disagreement. The visual end indicates the limit of support. The exposed centre remains grass. No painted hatching was established there.

## Reproduction

Run the registered access pass followed by `triangle_rim.prepare(stage_dir, folder, info)` before the ordinary apron patch and gutter split. The private `-TurnPaint` integration uses `triangle_rim.extend` immediately after the other turn strokes on the same marked display mesh. Use matching options on both sides of a flank comparison. No separate texture, overlay or collision mesh is added.

The 8 cm support envelope limits subdivisions around the missing shoulder. The branch splitter preserves shared vertices, original paving, and every previously accepted and held access decision. A wider 14 cm trial included one extra face disagreeing with the mobile ground. The narrower envelope excludes it. Every added face must pass the normal airborne and aerial surface classifier, all four mobile height probes, the original road and hazard exclusions, and contact with the collision terrain. The paint then needs five centimetres of clearance all around, including from earlier marks.

In the isolated B27 replay, 253 faces supplied 1.2875 m² of additional supported paving. The largest mobile residual was 72.52 mm and the largest display-to-collision offset was 17.52 mm. Subdivision drift was below 0.1 mm. The margin adds 318 triangles and the stroke adds 864, including 566 painted faces. The stroke cleared the edge by 57.88 mm. The earlier branch and access records were identical to the control. The combined terrain had zero open interior edges and zero measured shared-edge gap. This is an offline check. Actual package placement, visibility and driving still need review.

Run `uv run --frozen pytest tests/test_triangle_rim.py` for the registration, interference and support checks. Compare the left approach near guide 4,964 m looking toward the access, and check the tip from the opposing direction.

Virtual Shizuoka FY2019 LP Ground, Ortho and MMS Ground 08MF8048 and 08MF8049, Shizuoka Prefecture via AIGID, [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/), processed by Touge. Guide © [OpenStreetMap contributors](https://www.openstreetmap.org/copyright).
