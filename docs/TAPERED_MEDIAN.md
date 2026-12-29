# Kojiri tapered grass median

The optional `-TaperedMedian` pass changes visual materials on the right-hand divider approaching Kojiri. It follows TurnPaint and IslandFinish. It leaves every driving vertex, collision triangle, paint assignment, gutter and earlier surveyed apron decision intact. It adds no barrier or physical kerb.

## Survey and limits

The [review register](../routes/skyline.tapered-median.toml) identifies one placement. Project EPSG:6676 east and north into the forward and left tangent at guide 4,973 m. Preserve absolute survey heights in metres. Local forward distance differs from station distance on the bend.

The B27 reference has a 52 cm generic divider. About 52% of its plan area lies outside the raised shape. Three FY2019 airborne passes (143, 144 and 145) show an approach widening from about 0.7 m to 1.8 m before a rounded nose. A provisional upper class uses returns 9.5–40 cm above the fitted right pavement rim. Fit the two transitions independently along the approach. Holding each flight out in turn misclassified 65 of 2,575 height samples. One miss exceeded 10 cm from a fitted boundary. This tests the step classification. It cannot certify absolute positional accuracy.

The archived `rim_uv` is a reviewed, conservative rendering of those observations. Individual flight omissions changed the fit by up to 13.3 cm at selected knots. The kerb is set back at least 38 cm from the display pavement in this control. Mobile data covers the rounded end only. Unshifted mobile pavement is about 5.2 cm higher locally. Of 3,300 usable 4 cm mobile cells near the end, 309 fell on the other side of the proposed height break and 14 missed by over 10 cm. Preserve this uncertainty. No global adjustment follows from this junction.

**The visual lip is flush.** On 359 raised airborne returns inside the proposed bands, the median elevation was 17.5 cm above the fitted pavement and 6.8 cm above the visible terrain. In the middle, grass returns rose about 20.6 cm above pavement. Nearby airborne intensity changes suggest a 15–25 cm material transition. The 19 cm concrete width is an estimate. The contact mesh already carries much of the rise as a slope. Proposing the median measured lip height at 2.5 cm intervals exceeded the 10 cm collision discrepancy limit at 649 of 1,672 exterior probes, peaking at 17.5 cm. Even a uniform 2 cm rise lacked consistent lower-envelope support. Keep the slope and record the shortfall.

The two strips run from local forward −26 m to about −5.68 m. The upstream end stays open because the survey continues beyond the reviewed span. The display adapter omits 22 registered generic kerb strips plus four hazard and reflector strips. No return above 35 cm occurred among 78 nearby samples at that generic post. Other high clusters remain unclassified. No new signs or traffic directions are inferred.

## Repeat and check

1. Use a private prepared Skyline stage with the verified painted junction and final island finish. Enable the pass alongside the existing TurnPaint and IslandFinish options. It needs registered local LP Ground, Ortho and MMS Ground inputs. Run `uv run --frozen python -m pytest -q tests/test_tapered_median.py` for synthetic regression checks.
2. `tapered_median.prepare(stage_dir, folder)` checks earlier receipts, source archives and the local survey frame. Mobile cells are computed from the lowest 45 mm of each 4 cm bin or read from the registered cache. The proposed `band_xz` is a reviewed cut in stage metres, x east and z south. Its deviation from the 19 cm proposal must stay below 3 mm to avoid tiny faces at the precision of the original mesh.
3. Split only the original grass triangles, on their own planes. Check every prior vertex and protected face, full edge pairing and attachment, overlap with other objects and the complete intersection of new faces with collision triangles. Held or detached asphalt candidates retain their original grass. This leaves visible irregular margins where support is uncertain.
4. Reproduce the material assignments in `render/touge_tapered_median.json`. The display-only `render/touge_tapered_surface.glb` reuses the existing road and paint buffers. `check(stage_dir)` replays the registered decisions and rebuilds the full visual file for hash comparison. Rerun preparation to repeat the raw survey tests. `verify(stage_dir, report)` additionally checks placed triangle winding, material counts and the merged existing kerb slot.
5. Re-register after any local change to surveyed geometry, selected triangles, source products or plaza objects. Preserve the old rejections. Do not copy this footprint or infer a global threshold correction on another road.

### Pavement decisions

Each candidate has a centre probe and three probes 60% toward its corners. Every proposed group must connect by shared edges to an accepted apron or meet the pavement boundary. The displayed material is visual side paving only. Grade exceptions never alter contact.

| Registered outcome | Faces | Rule in the copied control |
| --- | ---: | --- |
| `survey` | 1,112 | Standard airborne ground, obstruction, slope and photographic tests with no mobile disagreement |
| `mobile_grade` | 74 | Steep display slope with all non-grade checks, nearby low returns and mobile confirmation |
| `strip_grade` | 220 | Mobile coverage absent. At least two distinct airborne strips support the full face independently. |
| `disagree` | 65 | Mobile height disagreement, kept out |
| `hold` | 450 | Insufficient ground, photographic, grade or obstacle support |
| `detached` | 6 | No supported connection |

Both grade exceptions require three low returns within 40 cm horizontally and 10 cm vertically at every probe, plus the original ground, imagery and obstruction tests. A mobile confirmation requires its third neighbour within 7 cm and median height within 10 cm. For a strip comparison, triangulate class-2 returns separately per flight. Evaluate height at each exact probe XY in a triangle within 70 cm, below 16% grade or equal, outside the raised footprint and with absolute residual at most 10 cm. A conflicting qualifying triangle from another strip vetoes the grade exception. This is a repeatability check on the source surveys, which also informed the original fit.

### Cost of the copied control

The combined pass assigned 20.14 m² of additional asphalt and 7.89 m² of concrete. It split 394 grass faces and added 539 vertices and 1,078 display triangles. The old 260 strip triangles are removed during visual assembly, giving a net 818 triangles and no additional texture or material section. Prior count records keep their pre-median values. The final display contains 56,218 apron, 862,611 remaining terrain and 653 new kerb triangles. Maximum interpolation error was 0.055 mm and maximum visual-to-collision discrepancy was 6.26 cm across face interiors. Geometry checks cannot certify an in-game drive.

Shizuoka Prefecture, VIRTUAL SHIZUOKA FY2019 LP Ground, Ortho and MMS Ground via AIGID, [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/), processed by Touge. Guide © [OpenStreetMap contributors](https://www.openstreetmap.org/copyright), ODbL.
