# Kojiri side-road paving

The optional [branch adapter](../integrations/branch_apron.py) continues the
visible lake-road surface past the [splitter island](KOJIRI_ISLAND.md). It
assigns the existing apron material to whole faces of the display terrain.
It adds no lane, collision, barrier, navigation or pace notes. Leaving the
through road still puts the car on the original terrain physics.

## Where the evidence ends

The old apron stopped near the junction. The ordinary junction crop runs
out partway along the branch. A broad exclusion around the island and mixed
returns at the kerb left strips of grass beside the paving. The
[reviewed envelope](../routes/skyline.branch.toml) follows the turnoff to
24.8 m left of the guide tangent at 4,973 m. It stops where the compact
visual terrain begins to disagree appreciably with the underlying collision
mesh. In the trial beyond that boundary some differences exceeded 30 cm.
The far end can still be seen when looking across the junction.

Use the local rigid frame in metres, with **u** forward and **v** left.
The geographic frame is JGD2011 / Japan Plane Rectangular CS VIII
(EPSG:6676), east then north. Z retains the source LAS height reference.
The display mesh stores east offset, up and south offset in that order.
There is no offset applied to mobile observations or to neighbouring tiles.

[Virtual Shizuoka FY2019](https://registry.opendata.aws/virtual_shizuoka/),
Shizuoka Prefecture via AIGID, [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
Touge processed LP Ground and Ortho sheets 08MF8048 and 08MF8049, plus
MMS Ground 08MF8048. The guide credits
[OpenStreetMap contributors](https://www.openstreetmap.org/copyright).
See the [source register](../DATA_SOURCES.md) and [mobile coverage](MMS.md).
Keep raw data and generated previews private.

## Read the decision map

The register covers 3,067 candidate triangles. Each row corresponds to a
`branch_` role in the diagnostic GeoJSON. Areas are horizontal projections of
whole faces. Original classifier results are retained for each group.

| Role | Faces | Area m² | Display and evidence |
|---|---:|---:|---|
| survey | 2,549 | 291.318 | Pave. Ordinary LP ground, slope, raised-return and photo checks passed. |
| mobile | 215 | 2.042 | Pave. Dense mobile samples support the surface height beside the kerb. |
| mixed | 84 | 1.156 | Pave provisionally. Low returns coexist with weak or conflicting signals close to the kerb. |
| setback | 201 | 1.291 | Pave as a visual design choice. These faces intersect the measured outline where the installed island is inset. |
| unresolved | 10 | 0.093 | Retain terrain. Insufficient or contradictory evidence. |
| detached | 1 | 0.010 | Retain terrain. No edge-connected path to the existing apron. |
| rim | 7 | 0.076 | Retain terrain. The full-resolution driving surface crosses part of these display faces. |

The 215 mobile faces include 139 photo rejections, 9 raised-return warnings
and 67 faces with insufficient airborne ground support. A supported height
alone cannot identify asphalt. The 84 mixed faces include 42 photo
rejections, 35 raised-return warnings, 5 weak ground cases and 2 steep
faces. For this provisional fill all four probes must have at least three of
the ten nearest non-noise LP returns within 40 cm horizontally and 10 cm
vertically. The face must be within 45 cm of the installed kerb. The
setback group records the intentional design margin separately, even where
the ordinary classifier agrees. Its whole-face area exceeds the actual
setback strip.

## Reproduce a build

1. Prepare a fresh compact display surface with the measured island and
   sign fixtures, aligned apron edges and the
   [three approved material patches](APRON_REVIEW.md). Use the normal
   source archives and processed route folder. The branch step checks
   both local LP archives and the original photography. It reads the
   registered mobile review from TOML without downloading data.
2. In the private build flow call the adapter immediately after
   `apron_review.prepare`, before `apron.patch` and gutter selection.
   Pass its returned metadata to the existing patch.

   ```python
   from integrations import branch_apron

   info = branch_apron.prepare(stage_dir, folder, info)
   ```

3. After the build, call `branch_apron.verify(stage_dir, report)`. Check
   `render/touge_apron.json` under `branch_review` and the GeoJSON
   `display_paving` flags. The earlier 55 decisions remain independently
   verifiable. Their pre-extension baseline is in
   `branch_review.original_before`. A repeated preparation on a modified
   stage is rejected. Omit the step on a fresh stage to disable it.
4. Run `uv run --frozen python -m pytest -q tests/test_branch_apron.py`.
   The synthetic cases cover shared edges, shifted or reversed faces,
   crossed diagonals, missing or double coverage, stale inputs, rejected
   assignments and displaced supports.

### Renew a registration

Inspect the ortho, airborne elevations and mobile cross-sections before
changing the envelope. Retain both the surveyed and installed outlines.
Review any changed candidate or support independently. A route update,
different registration or altered local triangle must trigger a fresh
review. Avoid copying a previous face list into the new geometry.

For a new mobile review, grid the [mobile returns](MMS.md) at 4 cm from the
registered tangent origin. Use the local 849.12–850.38 m height band and
average returns within 45 mm of each cell minimum, requiring two or more.
At each face centroid and its three corners moved 40% towards the centre,
compare the mesh height with the median of the nearest three occupied
cells. All three cells must be within 7 cm at each probe and each height
residual must be at most 10 cm. The maxima in this register are 6.981 cm
and 9.826 cm respectively. The figures describe agreement with the mesh,
without establishing survey accuracy or material type.

The adapter orders candidates lexicographically by their nine XYZ values,
keeping vertex order and winding. The position digest uses those ordered
triangles as little-endian float32. Mobile indices are zero-based ranks in
that order. The role digest uses the corresponding fixed-width 12-byte
ASCII labels. This allows distant terrain reindexing while rejecting any
change to local positions or approved decisions. Re-check withheld groups
against the full-resolution road before signing off a new register.

## Geometry and sightlines

Paired cuts on shared edges subdivide only the unassigned display terrain.
The adapter interpolates each new vertex once and withdraws unstable cuts
from both neighbouring triangles. It round-trips the written surface,
checks the entire terrain mesh and requires the exact original road rim.
For ground contact, it evaluates the height difference at every vertex
of every display and collision triangle intersection. This includes edge
crossings where two triangulations have different diagonals. A hole,
overlap or difference above 10 cm stops the build.

The isolated route replay added 1,670 vertices and 3,340 display triangles.
It assigned 3,049 additional faces (295.806 m²), bringing paving from
47,403 to 50,452 faces. All 305 selected gutter faces remained. There were
34,002 road attachment edges, zero open interior edges and zero shared gap.
The added interpolation error bound was 0.181 mm. The minimum kerb inset
was 5.2 mm and the nearest sign support was 38.3 cm away. Maximum branch
display-to-collision difference was 8.97 cm near the reviewed outer limit.
These are checks on generated geometry.

Inspect the through road in both directions. A local flat-colour depth
projection with a 1.32 m eye height and 80° horizontal field of view showed
the new paving in both straight approaches. Check forward at 4,954 m,
reverse at 4,997 m, and the island-facing views at 4,974 m (yaw −70°,
pitch −12°) and 4,990 m reverse (yaw +40°, pitch −8°). The broad side
glance still exposes the finite extent. The check excluded runtime
lighting, trees and vehicle physics. An in-game drive remains necessary.

## Final island check

The original island validator rejects any paving within 50 mm. The reviewed extension intentionally comes much closer to the kerb. An initial package failed this older check. In the new check, verify the entire signed-off face register against the packaged report, original survey configuration, ordered coordinates and decisions. Only the 3,049 approved extension faces can use the inset of 5 mm. Compare them to the actual serialized kerb polygon again, separately from the construction frame. All other paving retains the original 50 mm requirement. A missing or duplicated identity, a changed role, a contact or a face extending inside the kerb fails the build.

Of the extension faces, 595 are inside the older 50 mm margin. The minimum distance to the emitted kerb polygon is 5.242 mm. The previous 47,403 faces still clear by at least 73.626 mm. These are model clearances with float32 terrain vertices and a six-decimal kerb, not surveyed millimetre accuracy. The three vertical lip checks give 193, 197 and 204 mm. Inspect for strips of grass and seams under game lighting.
