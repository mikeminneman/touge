# Kojiri apron review

Two grass patches in the middle of the junction coincide with vehicle-sized
airborne returns. The mobile survey shows uninterrupted pavement. A third
patch lies outside the measured splitter kerb and inside the earlier, wider
split exclusion. The [review register](../routes/skyline.apron-review.toml)
changes the visible material of 55 existing terrain triangles on the forward
Skyline stage. Their combined area is 10.097 m². Wheel contact, timing,
road width, paint, terrain vertices, kerb and sign supports stay unchanged.

## Evidence and limits

[Virtual Shizuoka FY2019](https://registry.opendata.aws/virtual_shizuoka/),
Shizuoka Prefecture via AIGID, LP Ground, Ortho and MMS Ground 08MF8048,
[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Guide ©
[OpenStreetMap contributors](https://www.openstreetmap.org/copyright).
The register contains derived measurements. No imagery or raw points are
needed from the mobile archive during a normal build.

| Location | Faces | Area m² | Mobile points inside | Visible 4 cm cells | Largest mobile rise above local LP ground |
|---|---:|---:|---:|---:|---:|
| Left opening, guide 4972.53–4975.01 m | 13 | 2.888 | 126,398 | 1,807 | 7.1 cm |
| Opposite paving, guide 4973.92–4978.22 m | 21 | 7.158 | 210,908 | 4,465 | 8.6 cm |
| Splitter nose, local u 4.834–5.426 m | 21 | 0.050 | 1,336 | 30 | 6.0 cm |

The two elevated clusters have approximate plan dimensions 1.73 × 3.35 m
and 1.48 × 2.70 m. One crosses the driving lane. The photo shows a vehicle
near the opening. Survey passes can differ in time. The vehicle explanation
is an inference. Both openings also have a 15 cm perimeter check with no
mobile return more than 15 cm above local airborne ground. The nose instead
has a real raised kerb nearby. Preserve the [island](KOJIRI_ISLAND.md),
including its grass, sign supports and both protective outlines.

The lake road continues beyond the reviewed apron. The short side of the
splitter has asphalt outside the kerb, but wider material changes would
leave isolated or jagged edges, cross unresolved low-support areas or cover
the measured lip. The approved wedge stays at least 11.6 cm from the lip.
Keep the outer turnoff, scattered patches and receding edge open for review.

## Repeat the check

Use JGD2011 / Japan Plane Rectangular CS VIII (EPSG:6676), east then north
in metres, with unadjusted source LAS elevations. The local axes are forward
and left at guide 4,973 m, using the same smoothed normal as the apron
review. Stored precision supports replay and does not imply survey accuracy.

1. For a new review, transform each candidate whole terrain face and the
   [mobile returns](MMS.md) into this frame. Check the unfiltered mobile Z
   range against the median of the three nearest airborne ground points.
   Count all raw mobile points strictly inside each footprint.
2. Grid the mobile scan in 4 cm cells from the guide tangent origin. Average
   returns within 45 mm of each cell minimum in the local 849.12–850.38 m
   height range. Require at least two points in every sampled cell. Check
   each face centre and its three corners moved 40% towards the centre
   against the median of the nearest three occupied cells. Maximum search
   distance is 7 cm and maximum vertical difference is 10 cm.
3. Record the reviewed triangle positions and any transient LP exceptions.
   The position digest covers ordered XYZ triangles as little-endian float32.
   The LP digest covers millimetre east, north, Z rows as little-endian
   int64, sorted by Z then north then east. Changed positions, newly raised
   points, different frame or revised island require a fresh review.
4. For a normal build call `apron_review.prepare(stage_dir, folder, info)`
   after compact `apron.prepare(..., align_edges=True)` and use its return
   value for `apron.patch` before gutters. The adapter needs the measured
   island and fixtures. It repeats the ground, original photo, slope, split,
   footprint and connectivity checks. It only sets aside the exact 22 and 44
   reviewed LP returns for their respective patches. The nose permits no
   raised-point exception. Each patch must reduce or retain the existing
   grass boundary length and share a full edge with accepted paving.
5. Run `apron_review.verify(stage_dir, report)` on the resulting build.
   The private `render/touge_apron.json` stores the previous area, edge
   counts and face digest under `material_review.before`. Original rejection
   counts remain visible. The final face list, preview and diagnostic
   GeoJSON include all three material decisions. Omitting the optional
   step on a fresh build restores the original selections.

A repeated private B14 surface replay matched byte for byte, including the
preview and face register. It does not establish game behaviour or certify
a drivable branch.
