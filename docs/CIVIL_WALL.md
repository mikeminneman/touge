# Graded wall caps on the two skylines

**4.CE.001** · Compare the left wall from guide 6,800 m and then from 6,716 m. The first climbs through a hollow. The second can follow one straight grade in elevation. Drive both directions past 3,684 m to inspect the much longer downhill run.

## What the references support

The driver's private 29 December captures at 08:47:57 and 08:50:31 show a grey diamond-pattern face, a thin light coping and abrupt changes of direction along the top. The latter HUD reads 6.6 km. The nearby modelled wall spans about 6,555–6,601 timed metres or 6,799–6,844 guide metres. The HUD rounds distance, so this is a neighbourhood match. The pale sawteeth in the bank at 08:50:24 look different and may come from terrain shading. Keep them under separate review. There is no evidence here for adding continuous masonry across the gap.

The long dark wall at the middle bend of [Ashinoko Skyline 01](https://commons.wikimedia.org/wiki/File:Ashinoko_Skyline_01.jpg) has a comparatively even light upper edge. The wide view by Σ64, September 2012, [CC BY 3.0](https://creativecommons.org/licenses/by/3.0/), supports the visual treatment only. [MLIT's common works specification](https://www.mlit.go.jp/tec/r08dobokukoujikyoutsuusiyousyo/honbun03_syo02_setsu05.html), section 3-2-5-1, items 5, 7 and 8, describes diagonal coursing where unspecified, closing gaps on bends and protecting the crest and ends. [The regional standard cross-section](https://www.cgr.mlit.go.jp/chiki/doyroj/pdf/r2_7_manual_an_bassui.pdf#page=29), section 3-8, distinguishes the top concrete from the sloping block face. Neither reference establishes the longitudinal grades at these stations. The smoothing distances, bounds and overlap are modelling choices.

## How the fit works

The [existing continuous fit](CONTINUOUS_COPING.md) first has to pass unchanged. The new option works only on accepted, unedited steep-ground profiles. Each wall is solved independently in horizontal metres along its actual base. IR coordinates are east, survey elevation, south. The preview uses east, north, up relative to the registered origin. See [survey sources and datum limits](../DATA_SOURCES.md) for Virtual Shizuoka FY2019, processed by Touge under CC BY 4.0, and the guide © OpenStreetMap contributors. No elevation shift or image pixels are introduced.

The solver keeps visible face area while penalising changes of grade and the sharpest local bend in elevation. The crest stays below or at the source height at every knot. A change may lower the previous crest by at most 0.60 m or one quarter of the previous exposed rise, whichever is smaller. It may raise it by at most 0.25 m. The original batter and panel count stay fixed. The blocks, coping, end returns and laps are fitted together. On conflict the solver tries a sharper break, then smaller changes. Each trial repeats the complete surface and clearance tests. Keep the old run if none pass. The earlier cap-burial and marker-conflict exclusions still apply, including the [recess near guide 4,053 m](DRIVE_REVIEW.md).

## The two exposed plinths

At guide 6,800 m a ground triangle cut through the wall between two base samples 1.5 m apart. Checking the lip and crest only at their knots missed the spike. The revised check clips the face above the lip against every intersecting display triangle. A plane difference reaches its minimum at a corner of each clipped polygon. Missing coverage or less than 11 mm clearance rejects the trial. Check both the top and buried edge of the continuous plinth across every crossed triangle too.

At this wall and the long wall beginning near guide 3,686 m only, the trial brings the face support line toward the road by up to 0.22 m. The concrete lip can rise 0.30 m or fall 0.10 m relative to the previous lip. Its front follows the trimmed lower corners of the sloped blocks with a gradual lateral taper. The largest front-edge changes are 0.318 m and 0.498 m respectively. These are proposed display offsets against a coarse bank. The source observations, deck, ground, and collision stay fixed. Check shoulder appearance and proximity to the lane in motion.

A separate check compared the three packed layers with the earlier graded caps. The 1,751 changed quads in these two runs left at least 155 mm to the collision road perimeter in plan. Each also cleared the marker adapter's reserved radius by at least 398 mm. Both figures are local to the changed geometry.

## Build 43 comparison

Measure the vertical offset of each midpoint from a 5 m chord along the wall base, using the full length on a shorter run. Sample the midpoint about every 0.1 m. Straight uphill grades read zero. These numbers measure waviness and cannot verify the surveyed location.

| Measurement | Build 43 | Graded trial |
| --- | ---: | ---: |
| Median of 15 wall RMS offsets | 155.0 mm | 39.7 mm |
| RMS weighted by wall length | 149.4 mm | 62.0 mm |
| Left wall beginning at 6,555 m timed | 187.3 mm | 39.7 mm |
| Left wall beginning at 6,473 m timed | 132.4 mm | <0.1 mm |
| Plinth at 6,555 m timed | 132.8 mm | 35.7 mm |
| Plinth at 3,439 m timed | 76.9 mm | 5.2 mm |
| Minimum vertical face clearance, 6,555 m | −299 mm | +36 mm |
| Minimum vertical face clearance, 3,439 m | −183 mm | +97 mm |
| Block, cap and curb layer triangles, both windings | 38,904 | 38,904 |

The trial reduces the offset on all 15 eligible runs, totalling 792.61 m. The largest residual is 132.8 mm on the run beginning near guide 3,606 m. After rounding and reconstructing the transforms, all 187 internal joins retain at least 10.009 mm tangential overlap through the common height. The two other walls keep their previous geometry. Toe and face checks outside the two selected plinths, bank material transitions and the extent of real masonry remain open.

The private dry replay repeated the fit on a separate copy of the original untreated stage. Combining its wall strips with the same later objects as Build 43, including nine utility strips that share the cap material, reproduced all three preview meshes byte for byte. A fresh marker search returned the same 502 placements. The collision and roadside review files retained their original hashes. This exercise stops before package generation and in-game inspection.

## Reproduce locally

Run `uv run --frozen python -m pytest -q tests/test_civil_wall.py tests/test_visual_coping.py tests/test_coping_control.py`. The comparison reads the original Build 43 preview, matching private builder manifest, registered survey, marker plan and prepared stage. The ordinary recipe stays reproducible with its existing defaults.

```python
from pathlib import Path
from integrations import civil_wall

report = civil_wall.preview(
    Path("site/generated/projects/skyline/history/b43"),
    Path(".work/reviews/graded-walls"),
)
```

For a new private dry build add `-GradedCoping` alongside the existing `-CopingControl` in `scripts/build-stage.ps1`. The matching preparation argument is `--graded-coping`. Recreate downstream chord, camera, planting and finish controls against the new geometry before combining them. Preserve the earlier package. A separate drive must check the ends in motion, toe exposure and local material seams.
