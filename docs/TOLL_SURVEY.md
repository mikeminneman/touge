# Skyline toll gates, roof and road survey

At Hakone the ridge projects about **0.76 m beyond the eaves at each end**. Both roof slopes change pitch about 3.07 m each side of the ridge. At Minami the canopy is skewed 6.70° clockwise from the guide and falls 0.282 m to the left. Keeping those angles and the recessed channel along each Hakone eave preserves the shape visible on approach.

The [fitted sections and strip checks](../routes/skyline.toll-survey.json) describe the two canopy tops in the FY2019 airborne data. The laser does not establish underside clearance, kiosk dimensions, sign content, colours, structural capacity or conditions today. These dimensions support a visual reconstruction only.

| Quantity | Hakone | Minami, Hakone Pass |
|---|---:|---:|
| Guide anchor in metres | 749.0 | 12,939.5 |
| Ground archive | 08MF7057 | 08NF0105 |
| Roof centre (u, v), m | (+0.687, −0.251) | (+0.010, +4.260) |
| Roof yaw relative to guide | +0.032° | −6.700° |
| Maximum length × width, m | 15.546 × 17.351 | 7.805 × 17.141 |
| Centre top Z, m | 967.265 | 913.324 |
| Interpolated road Z at roof centre, m | 958.470 | 907.970 |
| Centre top above interpolated road, m | 8.794 | 5.354 |
| Local road grade along u | +1.64% | +1.45% |
| Local road grade toward v | −0.02% | −0.26% |

## Coordinate contract

Use the supplied guide frame at the anchor. The origin is east then north in JGD2011 Japan Plane Rectangular CS VIII, EPSG:6676 metres. Elevation is the original LAS Z in metres. No vertical offset or datum conversion was applied. The forward direction follows increasing guide station and left means driver's left in that direction. The local tangent comes from the shared apron frame. Do not add the fitted lane offset a second time.

For each canopy use x along the roof, y across to the left, starting at `center_uv_m`. With the stored yaw θ, rotate toward the left for positive angles.

```text
u = center_u + x cos θ − y sin θ
v = center_v + x sin θ + y cos θ
[E,N] = origin_EN_m + u forward_EN + v left_EN
Zroof = interpolate(profile_yz_m, y) + x slope_x
Zroad = z0_m + u slope_u + v slope_v
```

The two end points for section row i have x equal to ±0.5 × `profile_lengths_m[i]`. Connect adjacent rows along each end. At Hakone the length varies from 14.016 m at the eaves through 14.608 m at the pitch breaks to 15.546 m on the ridge. The low Minami roof uses a constant length.

## Evidence and fit

The [survey script](../integrations/toll_survey.py) checks the guide and both archive hashes, checks that each 40 × 30 m crop lies wholly inside its sheet and streams every LAS return in those bounds. It separates class 2 road samples from non-ground samples in site-specific roof windows. All dimensions below use the same survey. The residuals measure fit to those observations. They cannot bound absolute error against an independent instrument.

* **Hakone.** Fit yaw, ridge position and height, longitudinal slope, shared knee distance and the two pitch ratios with a robust soft-L1 loss. The inner pitch is 0.5995 (30.94°), flattening to 0.2383 (13.40°) outside the knees. Estimate the gable projection from opposite tail quantiles of x in sixteen half-metre bands of absolute y and a linear fit of length against panel height. The median span residual is 20 mm, with a 95th percentile of 69 mm. The outer panels reach about 964.26 m Z, then drop into a narrow recess at 963.98 m with an outer lip about 964.20 m. The section pools both sides, uses 40 mm sampling bins at the edges and represents each transition by an 80 mm bevel. Bevel shape and gutter construction are approximations.
* **Minami.** Fit a common skew to both long edges in 0.70 m strips. The 95th percentile edge residual is 84 mm. Trim the outer 0.2% of each coordinate after rotation to bound the footprint. Fit a plane inside margins of 0.55 m along x and 0.45 m along y to reduce edge bias. The result rises 0.40% forward and falls 1.64% toward the left. Small departures around the rim do not establish a second ridge.
* **Road.** Fit a robust local plane to three strips of classified pavement within 12 m either side of each anchor, excluding the raised structures where practical. The fit spans a gap. Within 3 m either side of the anchor Hakone has no selected road samples and Minami has 108. Raised features and changing crossfall contribute to the remaining errors. Use the registered mesh for wheel positions and clearances.

| Sample set | Hakone count | Median / P95 absolute Z error | Minami count | Median / P95 absolute Z error |
|---|---:|---:|---:|---:|
| Interior panels | 9,702 | 12 / 33 mm | 4,843 | 9 / 25 mm |
| All roof-window samples including edge returns | 11,551 | 12 / 76 mm | 5,886 | 10 / 55 mm |
| Road strips | 2,473 | 18 / 48 mm | 4,718 | 21 / 83 mm |

For comparison, least squares on the same interior samples with a single gable at Hakone (constant, x, absolute y) gives 160 / 324 mm. A level plane at Minami (mean Z) gives 74 / 124 mm. These comparison fits isolate the section shape and do not measure the earlier game assets.

Refitting each flight strip separately gives Hakone ridge lengths from 15.43 to 15.54 m, ridge positions v from −0.289 to −0.236 m and peak Z from 967.252 to 967.272 m across strips 141–143. Minami strips 91 and 92 give lengths 7.76–7.85 m, yaw −6.83° to −6.47° and centre Z 913.322–913.327 m. Expect edge uncertainty on the order of a decimetre. The stored decimals preserve replay and joint alignment. Strips share survey control and are not independent surveys.

## Reproduction

With the two local FY2019 LP Ground archives already present under `data/raw/2019/LP/Ground/08`, run from the repository root.

```powershell
uv run --offline --frozen python -m integrations.toll_survey --out .work/reviews/toll-models/replayed.json --plot .work/reviews/toll-models/survey.png
Get-FileHash .work/reviews/toll-models/replayed.json, routes/skyline.toll-survey.json
uv run --offline --frozen python -m pytest tests/test_toll_survey.py tests/test_toll_sightlines.py -q
```

The UTF-8 register uses LF line endings. Its SHA-256 is `550798931cf706a5bd26bce6ed96e89ccf3ba7b4fbb89e41f373d3e9d5a9dba3`. The optional private plot uses equal horizontal and vertical units within each panel. For the transverse section it projects each sample back to roof x = 0 by removing the fitted longitudinal grade. The green points include both approaches. A visible green point below a roof does not mean a laser pulse penetrated it.

## Driver and chase-camera checks

[The visibility audit](../integrations/toll_sightlines.py) accepts each gate's proposed triangles in absolute east, north, LAS Z metres. It pins Build 43, the local ride index, processed road and mesh, then verifies that the ride stations and positions round-trip to the same registered mesh. It uses horizontal distance along that centreline through the one open lane in both directions. Guide metres locate the gate and report any obstructions.

At every 0.5 m from 35 m before to 35 m beyond the anchor, test a forward eye 1.40 m above centre and a reverse eye 1.50 m above centre. At 10, 20 and 30 m ahead, aim at the centre and at offsets ±0.65 m, 30 mm above the banked and crowned surface. A chase camera follows the path 7 m behind at height 2.45 m and looks at the driver's eye. That makes 2,538 driver segments and 282 chase segments per site. Double-sided intersections include shared seams and coplanar contact. The report gives separate counts by direction and up to three blocked examples per direction and camera.

The local Build 43 preview with the complete station models recorded zero blocked driver segments and zero blocked chase segments in each direction at both gates. This checks occlusion by the added triangles alone, treating glazing as opaque. Existing scenery, other lines, other replay poses, a car's body, physics, braking distance and live gameplay remain outside that test.

## Source

出典：静岡県 VIRTUAL SHIZUOKA（静岡県3次元点群データ）. Processed FY2019 LP Ground, Shizuoka Prefecture via AIGID under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Guide © OpenStreetMap contributors under ODbL. See [project source notes](../DATA_SOURCES.md) for the archive inventory, terms and guide provenance.
