# Two additional shoulder cues

Two short depressions have enough evidence for a narrow material change on the existing terrain. Neither the wheel surface nor the centre of the displayed depression gains the missing depth. The six [earlier stretches](GUTTER_LINING.md) keep their original 305 faces. Omit the optional pass to retain exactly that surface.

The [register](../routes/skyline.gutter-extension.toml) uses forward **arc** metres for bin boundaries. Enter **guide** metres in the local viewer. Both runs lie on the left. Their combined length along the fitted road is 6.333 m. The display and collision samples below come from the same XY as the held airborne returns.

| Guide m | Arc m | Additional width | LP depths by strip | Held centre samples | Median absolute display / wheel errors |
| --- | --- | ---: | ---: | ---: | ---: |
| 12,205.74–12,209.00 | 12,191.87–12,195.10 | 34.3 cm | 6.6 / 7.4 cm | 10 | 8.6 / 9.2 cm |
| 12,824.48–12,827.58 | 12,809.75–12,812.85 | 26.6 cm | 10.2 / 10.3 cm | 8 | 8.6 / 8.6 cm |

The first mask has 7.0 cm pavement clearance and differs from collision by −21.7 to +1.0 mm over its footprint. The second has 59.9 cm clearance and differs by −8.7 to +13.9 mm. The wider run at 12,829.12–12,835.32 m passes the original station test at 9.7 cm median floor error. Its 18 held centre returns give **11.2 cm** median error against the displayed ground at the surveyed positions. Keep it out. At 12,202.84 m the proposed upstream continuation also fails, with 49.1 mm display-to-wheel disagreement at an interior edge crossing.

## How to repeat the local review

Use the locked environment, full-resolution processed Minami and Skyline sources, and a private prepared stage with approach paint and the original gutters. Retain the matching raw FY2019 LP Ground ZIPs for 08MF9184 and 08NF0104. No game, footage or downloads are required during the review. From the project root with `$stage` set to the local prepared directory, run

```powershell
uv run --frozen python scripts/review_gutter_extension.py --stage $stage --survey data/processed/skyline --out .work/skyline/gutter-review
uv run --frozen pytest -q tests/test_gutter_extension.py tests/test_gutter_builder.py tests/test_drainage_lining.py
```

The [review script](../scripts/review_gutter_extension.py) writes `gutter-review.png` and `gutter-review.json` to a separate local directory. It samples the prior taper surface where present and otherwise the approach surface. Use the stage viewer at guide 12,206 or 12,824 to inspect the prepared lining. The figure shows the unmodified transverse profiles, so it can also be generated on the control. Its shaded bands indicate the proposed material. Keep charts, source positions, survey archives, plant and marker plans, prepared stages and game products out of source control.

## Recovery and uncertainty

- The B30 review covered 272 source traces outside the reserved study areas. Of 744 disjoint bins, 429 had enough points in the training and held subsets and 318 repeated a dip of at least 4 cm. Of 62 maximal runs of at least two adjacent confirmed bins, only the original six passed every gate. Smaller contiguous windows recovered the Minami candidate. Overlapping windows share observations.
- The native section inventory ends at 12,800 m and resumes at 13,120 m. The second trace comes from the full-resolution `skyline/junctions/cloud.npz`. The top-level preview crop skips 15 of every 16 points. The same search found no qualifying addition on the north connector.
- The [detector](../integrations/gutter_source.py) anchors 1.5 m search bins at arc zero. It removes grade and crossfall, fits shoulders at 5 cm lateral increments using training points and breaks at missing support or an abrupt lateral change. It then repeats the existing station detector. A hash binds all 93 connector samples. The original LP bands, width checks, gap checks, paint clearance and mixed-height exclusions apply to both proposals. The first source trace retains 14 edge warnings and the second 93.
- Each selected bin must repeat at least 4 cm below both flanks in both acquisition strips. The estimated half-depth edges differed by at most 3.7 cm at Minami and 6.1 cm at the connector. The two lines belong to the same survey. Candidate selection used those results. They provide a repeatability check only. Shifting the 1.5 m search grid by quarter-bin increments and swapping the two proposing and checking strips produced a 2.4 cm connector dip in one of eight trials. Four Minami re-searches had abrupt offset changes. Keep the fixed reviewed traces and revisit any automatic extension. No mobile observations independently confirm either location.
- The [terminal partition](../integrations/gutter_extension.py) adds a held-point floor test on both meshes, with at least eight returns, median absolute error at most 10 cm and maximum 15 cm. Existing clearance, 25 mm overlay, attachment, terrain continuity and placement checks remain mandatory. The material shares the original neutral procedural lining. Aerial evidence does not establish a grate, open slot or specific construction. The actual view from the car still needs inspection.

## Build contract

Enable `-GutterExtension section` to include only Minami or `-GutterExtension both` to include the two reviewed windows. The terminal ground operation follows the tapered median. Build the unpainted flank reference with the same mode first. Then add the registered flanks with unchanged planting inputs. Use the same extension mode for all later sparse marking and white finish comparisons. The final native verge cuts can subdivide nearby ground differently, so counts from an untreated stage cannot certify a treated one.

The section-only case adds 78 input triangles and 39 lining faces. Both add 160 input triangles and 84 lining faces over 1.985 m², taking the original slot to 389 faces. The prior receipt counts always describe their own surfaces. The pre-verge counts appear under `touge_gutter_extension`. The package report supplies the final rendered counts. No new material, UV mapping, sign, collision or gameplay section is introduced.

Local coordinates use EPSG:6676 easting and northing in metres with original LAS heights. Stage ground uses local east, absolute up and local south. The exact vertical realization remains unverified. Derived from Shizuoka Prefecture, Virtual Shizuoka FY2019 LP Ground and Ortho via AIGID, [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/), processed by Touge. Guide © [OpenStreetMap contributors](https://www.openstreetmap.org/copyright). See [data sources](../DATA_SOURCES.md).
