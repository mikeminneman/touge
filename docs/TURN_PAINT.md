# Kojiri side road paint

Use `-TurnPaint` on a Skyline package with `-SlipRoad` and `-ApproachPaint`.
Keep the original approach, branch, apron, compact terrain, marker and
gutter options. The [reviewed entries](../routes/skyline.turn-paint.toml)
cover the side road at the 4,973 m tangent. The
[triangle rim](TRIANGLE_RIM.md) has its own survey and pavement margin.
Both selections are required together. Without the switch the original
approach receipt and white faces stay unchanged.

The white lettering reads **止まれ** for vehicles approaching the main road
from the branch. The painted shapes are traced from mobile observations.
The builder never substitutes fonts or adds a stop instruction to the
through route. The branch remains a scenery feature.

## Survey review

Read the [source policy](../DATA_SOURCES.md) and [approach notes](APPROACH_PAINT.md).
Use EPSG:6676 easting, northing in metres and the original LAS heights. Set
the tangent at the reviewed guide station as positive u, the left normal
as positive v. The stage uses east, up, south metres. The side road heads
towards increasing v. The table describes local offsets, not guide stations.

| Selection | v range in m | Mobile white / tested | Bright LP / ground | Assessment |
| --- | ---: | ---: | ---: | --- |
| 止 | 11.40–13.84 | 554 / 556 | 11 / 21 | High |
| ま | 14.52–16.88 | 653 / 659 | 18 / 32 | High |
| れ | 17.64–20.00 | 657 / 659 | 19 / 26 | High |
| Second arrow | 20.88–24.92 | 576 / 586 | 16 / 26 | High |
| Side road centre | 4.10–43.65 | 2,598 / 2,704 | 93 / 172 | Medium beyond mobile coverage |

The existing near arrow, two opposite arrows and twelve toll hatches
remain in the base layer. Both provisional hatch warnings remain. Keep
the broken chevrons at the kerb, edge-clipped far symbols, possible
coloured markings and the unseen ends out of this selection. The far
limit leaves at least 32 cm inside the verified apron. A line continues
in the photo past the reviewed surface. The cut at 43.65 m is a modelling
limit. The mobile coverage of the stripe ends around 32.2 m.

### Reproduce the review

The linked [slip register](../routes/skyline.slip.toml) pins the local
archives. The ordinary build replays approved outlines using the registered
survey frame and surface controls. The mobile and flight counts are review
evidence. For a new survey, repeat these checks before updating the contours
and pins.

1. Decode mobile LAS with the streaming reader in `scripts/extract_mms.py`.
   Use 4 cm cells from (−28, −12) to (20, 50), local u, v in metres, between
   elevations 840 and 870 m. Retain samples within 45 mm of each cell's
   lowest return. Average the three RGB channels separately and divide by
   65,280. Select cells with two or more returns and the lowest mean channel
   above 0.65. For the two numbers in the mobile column use cells whose
   centres lie inside the final contour, three or more returns and the
   0.62 threshold. These counts reuse the mobile source.
2. Review each character and arrow separately. Merge occupied 4 cm squares
   and close gaps with a 15 mm buffer followed by its inverse. Keep parts
   over 0.012 m² and holes over 0.004 m². Simplify by 22 mm preserving
   topology and register vertices to 1 mm. A lower 0.48 threshold joined
   two distinct strokes in the first and third characters. Retain their
   open spaces and the enclosed hole in the second.
3. For the centre use mobile cells above 0.62 within 22 cm of
   `u = 0.65 - 0.237 v` from v = 4.1 to 31 m. Fit u against v by least
   squares. The fit gave `u = 0.63501 - 0.23616 v`. Count occupied 4 cm
   cells and divide the covered area by the fitted length. At thresholds
   0.62, 0.65 and 0.70 the resulting widths were 15.5, 14.9 and 13.9 cm.
   Use 15 cm. The archived estimate is specific to this arm.
4. Check class 2 airborne intensity over 1,300 inside the masks, separately
   for flights 143, 144 and 145. The existing junction crop stops around
   v = 15 m. Use original LP Ground for the full continuation. In ten equal
   intervals from v = 4.1 to 43.65 m, count bright hits against the clipped
   strip. Each has at least four. In the same intervals sample the ortho
   on the 4 cm grid and count distinct 20 cm projected-coordinate bins
   with the minimum RGB channel above 165 within 60 cm of the clipped
   strip. Each interval has at least 21 bins. The displacement changes
   along the branch. Treat this as corroboration only. No registration
   shift has been applied.

## Integration checks

The [adapter](../integrations/turn_paint.py) runs after the base approach
paint. The triangle margin first needs a small prepass after slip paving
and before the gutter partition. The two paint passes then split only
previously untouched, registered apron faces on their existing planes.
The combined approach file uses the original white material. Every prior
face ID remains stable during each additional paint pass.

A B27-derived offline trial gave these increments over the same stage
with base approach paint.

| Layer | Added triangles | New white faces | White area in m² |
| --- | ---: | ---: | ---: |
| Triangle margin | 318 | 0 | 0 |
| Branch marks | 1,318 | 683 | 10.092 |
| Triangle stroke | 864 | 566 | 1.845 |
| Total | 2,500 | 1,249 | 11.937 |

The combined approach register held 1,825 white faces. The display TIN
had 34,002 road attachment edges and no open interior edges. The nearest
new marking was 28.6 cm from existing through paint and 84.5 cm from a
base approach mark. Existing collision hashes, road vertices, prior paint
and gutter triangle geometry were unchanged. Local mask boundary error
was under 0.13 mm and the largest paint plane error was under 0.034 mm.
These are numerical replay checks, not estimates of real survey accuracy.

**Rebuild dry controls when switching the triangle margin.** It changes
the apron and gutter surface hashes and their integer IDs. The first dry
control for wall coping needs the plain boxes and unsplit grass preview.
Omit `-MarkerFinish` and `-IslandFinish` there. Add them later, after
the guard has its own registered control. Regenerate the chord reference,
planting plan and unpainted flank reference against compatible surfaces.
Keep the same selection when replaying each dependency. Validate final
timing, visibility and appearance separately in game.

Run `uv run --frozen pytest tests/test_turn_paint.py tests/test_triangle_rim.py tests/test_approach_paint.py`.
For a private visual review, inspect the junction looking along the branch
and from the reverse direction. Check the island point, the gap between
the arrows and the three worn strokes. The preview colour approximates
the game material.

Virtual Shizuoka FY2019 LP Ground and Ortho 08MF8039, 08MF8048 and
08MF8049 and MMS Ground 08MF8048 and 08MF8049, Shizuoka Prefecture via
AIGID, [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/), processed
by Touge. Guide © [OpenStreetMap contributors](https://www.openstreetmap.org/copyright).

## Replay the evidence viewer

Run the following from the repository root. Replace PREPARED with a matching private stage directory after access paving, for example the b27 control. It must retain the verified branch and slip road receipts. The parked game and live mod files are never needed.

```powershell
uv run --frozen python -m scripts.turn_evidence PREPARED
uv run --frozen python -m pytest -q tests/test_turn_evidence.py
node --test site/turn-model.test.mjs
```

[Reading the road at Kojiri](http://127.0.0.1:8711/turn.html) puts the photo, the vehicle samples and the approved shapes in the same frame. Positive v goes away from the main guide. A driver approaching the junction faces decreasing v, so the near-to-guide character 止 appears at the top. Move over the panels to follow one physical location, choose Airborne LiDAR to see flight returns, or enable outlines. Dashed shading means missing vehicle coverage. The final section of centre stripe is an extrapolation of stroke width, with independent evidence for its course.

The command checks every local archive hash, reprojects all samples and recomputes the fixed counts. The survey check uses the unrounded colour response above 62%. The slider uses whole percentages rounded down. It lights vehicle cells with at least two measurements. “Inside” counts only those with at least three measurements and a centre inside the approved polygons. Moving the slider never edits the register. Each displayed percentage is a colour response. It is not a confidence probability.

The private export contains 24,983 classified ground returns from three flightlines and an 18 by 46 m grid at 4 cm spacing. Replaying the scan twice produced the same fields and index. Both the orthophoto and airborne measurements use the original Virtual Shizuoka survey year. The tracing and vehicle counts reuse the same inputs, so passing the checks cannot establish current paint width or absolute accuracy.
