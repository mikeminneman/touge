# Kojiri signs and pavement numerals · 4.CE.004–005

At 08:49:01 the driver's private screenshot shows the plain blue panel to
the left of the through road. Compare [the new face near guide 4,974 m](http://127.0.0.1:8711/pass.html?project=skyline&layer=reference&vs=43&study=civil&m=4974&yaw=-34&pitch=5&map=0)
and [the first amber 40 after the junction](http://127.0.0.1:8711/pass.html?project=skyline&layer=reference&vs=43&study=civil&m=5064&pitch=-7&map=0).
Use the comparison slider to see the original Build 43. This is a local
visual study. The game files, collision, traffic rules, pace notes, archives
and scenery overrides stay unchanged.

## Read the signs from the correct side

The [earlier enamel study](SIGN_FINISH.md) established the profile and colours.
The two ordered profile points in [the fixture register](../routes/skyline.fixtures.toml)
run towards the observer's **left**. A plot with increasing distance along this
axis from left to right reverses every character and arrow.

To repeat the reading, take the FY2019 MMS Ground 08MF8048 returns from source
116, in EPSG:6676 easting and northing with original LAS elevation in metres.
For each plate use the midpoint between its two top corners and their unit
horizontal direction `d`. Select points within 35 mm of the vertical plane and
within the profile's height range. Plot the **negative** dot product of
horizontal displacement with `d` against elevation. Interpolate the red channel
over this grid for inspection. Red provides good contrast on the blue board
despite the scan's colour cast. White characters are also visible on the
triangle. Treat the reading as an interpretation of one mobile pass.

| Plate | Evidence and implementation |
| --- | --- |
| K4 at 4,978.44 m | Through arrow under 元箱根, 関所跡 and 箱根峠. Left arrow between 仙石原 and 大涌谷. The pale header is clear, with 富士山ビュースポット the probable reading. A small Fuji silhouette and 三国峠 are less distinct. The faint prefix and smallest lower line remain omitted. |
| K5 at 4,976.80 m | The red inverted triangle reads 止まれ. The [side-road view](http://127.0.0.1:8711/pass.html?project=skyline&layer=reference&vs=43&study=civil&view=stop&m=4972&map=0) faces it. The stop instruction belongs to the branch. Drivers passing on the through route see its edge and then its back. |

The Japanese-only face agrees with the 330-A illustration in [MLIT's
comparison of sign layouts, p. 3](https://www.mlit.go.jp/common/001181372.pdf#page=3).
The Japanese-only lettering comes directly from the return colours. The
redraw uses the measured 0.711 × 0.65 m envelope. K4 is a small
destination board with local graphics. Its layout follows the scan.

The artwork uses locally typeset BIZ UDGothic Bold, original arrows and a
simple drawn mountain. No survey pixels, fonts or photographs are bundled
in source. [BIZ UDGothic distribution and licence](https://github.com/googlefonts/morisawa-biz-ud-gothic/blob/main/OFL.txt).
One continuous face covers the fifteen separately UV-mapped red courses,
so the text appears only once. Both faces sit 1.5 mm above the old enamel,
within the 3 mm folded rim. The posts and metal backs are unchanged. At
1,920 × 1,080 the lane projection near 4,974 m, yaw −43° and pitch +1°,
spans about 183 × 251 pixels on K4. K5 faces away there.

## Locate the amber 40s

The [Shizuoka police installation criteria, p. 33](https://www.pref.shizuoka.jp/police/_res/projects/project_police/_page_/002/005/384/kizyun2.pdf#page=33)
and [National Police Agency guidance, p. 126](https://www.npa.go.jp/laws/notification/koutuu/kisei/kisei20240726_5.pdf#page=131)
distinguish the maximum-speed road marking (105) from the roadside sign
(323). A road marking may be used on its own or alongside a sign. This
study infers no roadside disc from a road numeral and assumes no regular
repetition interval. A [Japanese yellow thermoplastic 40 specification](https://www.pref.okayama.jp/uploaded/life/1014164_9787705_misc.pdf#page=133)
is a comparison from Okayama. The actual hue and shape here come from
the route observations.

[Ashinoko Skyline 01](https://commons.wikimedia.org/wiki/File:Ashinoko_Skyline_01.jpg)
by Σ64, September 2012, [CC BY 3.0](https://creativecommons.org/licenses/by/3.0/),
shows an amber 40 beyond the striped taper on the left departure from
Kojiri. This is consistent with the forward 5,076.5 m window. The old
[drive at 0:53](https://www.youtube.com/watch?v=YOIXo6VXK28&t=53s)
also shows an orange 40. Its exact station remains unknown. Neither
reference supplies metric dimensions.

The [review register](../routes/skyline.civil-speed.json) covers 24
manually screened warm patches in the south part of the road. The
[survey check](../integrations/civil_speed.py) fits an original elongated
four and zero to each flight separately. Each fit has to predict the
intensity on all other flights and beat shifted, mirrored, upside-down and
rotated controls. A second check compares median red minus blue on and
off the strokes in the orthophoto. Sampling at 10 cm does not increase
the original 20 cm image resolution. The numerical gates are review
choices. The flights share one survey campaign.

* **18 accepted estimates** include ten in the forward lane and eight in
  the reverse lane. Across 13,118 accepted ground returns, the weakest
  cross-flight correlation was 0.731. The smallest advantage over a
  36 cm lateral shift was 0.160. The smallest aerial colour contrast
  was 23 levels. All 216 flagged guide rows in these windows stay flagged.
* **Six held** include three weak colour checks, a confused outline at
  7,055.5 m, a sheet boundary at 12,156.5 m and an inconclusive fit
  opposite the toll inscription at 12,874 m. Nothing has been painted
  at these six locations. Unscreened sections remain open.
* The stencil is 1.30 × 5.00 m before fitting. Its axes are driver-right
  and driver-forward. Each pose records right and forward offsets in
  metres, width and length factors and lateral shear per metre. Turning
  both axes through 180° keeps the four on the left for reverse drivers.
  The recorded guide metres locate the fitting window, with the fitted
  position stored separately.
* Each estimated stencil is clipped to the display triangles and inherits
  their individual planes. The 18 footprints cover 53.58 m² in plan and
  add 2,811 triangles. Nearest other paint was 0.558 m away in the
  combined comparison. The WebGL viewer uses polygon offset. The separate
  review GLB raises the numeral faces 3 mm to accommodate other viewers.

The [generator](../integrations/civil_signs.py) needs a local
`BIZ-UDGothicB.ttc` or `BIZUDGothic-Bold.ttf`. To review the measurements
from the original survey, choose an unused local filename and run

```powershell
uv run --frozen python -m integrations.civil_speed .work/reviews/speed-check.json
uv run --frozen python -m pytest -q tests/test_civil_signs.py
uv run --frozen python -m scripts.civil_study
```

Compare the draft with the checked register before changing a placement.
Retain the older archive for comparison. The fully packaged native view,
legibility in motion, weathering and current roadside conditions remain
open for review.

Survey data processed by Touge from [VIRTUAL SHIZUOKA FY2019 LP Ground,
Ortho and MMS Ground](../DATA_SOURCES.md), Shizuoka Prefecture via AIGID,
[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
Guide © [OpenStreetMap contributors](https://www.openstreetmap.org/copyright).
