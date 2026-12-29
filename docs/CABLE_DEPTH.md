# Cable and bank evidence viewer

At the reverse view near guide 6,194 m, a cable along the right bank appears
to run underground. This is the left verge of the forward Ashinoko survey.
The [local generator](../scripts/cable_depth.py) compares the B31 display and
collision meshes with the original airborne observations. It makes no changes
to any fitted surface, post, road warning or package.

## Reproduce the view

Set `$b31` to the local B31 check's `paths.json`. The matching prepared
folder, archived B31 stage index, current ride index, Ashinoko road fit and
roadside detections, and the approved FY2019 Ground ZIP must exist locally.
The [register](../routes/skyline.cable-depth.toml) specifies the candidate,
flight strips, frames and measurement windows.

~~~powershell
uv run --offline --frozen python -B scripts/cable_depth.py --paths $b31
uv run --offline --frozen pytest -q tests/test_cable_depth.py
~~~

Open [the local cable review](http://127.0.0.1:8711/generated/projects/skyline/cable-depth/index.html)
on the running dashboard. Use the two post buttons and the deepest-point
button, or drag along the plot. The lower chart shows the cross-section.
Toggle the two strips separately. Dotted lines are sensitivity checks made
by triangulating each strip's ground points. Gaps between actual points
can span an unseen break in the bank.

The generator checks both survey frames, the stage origin, hashes from
the archive, the original LAS archive and the actual transformed cable
strips. It recovers the base using the existing sparse detector. It checks
every supporting triangle crossing along the cable and the second, independent
cross-section calculation at the deepest point. A changed registration,
missing support or conflicting terrain stops the review. The template
and observations stay separate. Only `index.html` and `evidence.json`
are written under the ignored `site/generated/projects/skyline/cable-depth/`
directory. No imagery, source data or reports need to be checked in.

## Findings and limitations

The highest strand clears the bank at posts 10 and 11 by 8.0 and 14.6 cm.
Two short stretches between them intersect the modeled ground. At viewer
guide 6,186.386 m, the top edge is 20.93 cm below the display surface.
Collision agrees within 1 mm there. The same point projects to 6,186.337 m
in the original road fit, which uses a different station sampling.

The base at survey station 6,185.5 m uses four ground observations 24–28 cm
roadward of the qualifying upper return. A shared terrain vertex 7 cm uphill
contributes 92% of the interpolated height at the crossing. Repeating its
eight-neighbour interpolation on each flight strip separately yields heights
81 cm apart. Neither resolves the actual slope under the cable. The return
distribution is compatible with a steep rise and overhead vegetation.
The identity, type and height of a distinct roadside barrier remain open.

Both strips show a low band 35–70 cm roadward of the candidate. The display
is a median 20.7 cm above 41 ground observations there. The median stays
20.2 cm across 36 samples excluded from the 50 cm terrain cache. Its shape
supports a trough. A drain lining or cover cannot be identified. Retain the
existing uncertainty flags and do not relocate the inferred posts, cut the
bank or fill the gap from this evidence.

Coordinates are EPSG:6676 easting and northing in metres, with original
survey Z. The transverse chart removes local grade within ±38 cm along
the road. Flight strips 146 and 147 are from one campaign. The
[mobile coverage audit](MMS.md) supplies no independent control at this
site. The view does not certify game rendering or real-world clearance.

Shizuoka Prefecture, Virtual Shizuoka FY2019 LP Ground 08MF8069 via AIGID,
processed by Touge under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
Guide © [OpenStreetMap contributors](https://www.openstreetmap.org/copyright),
ODbL.
