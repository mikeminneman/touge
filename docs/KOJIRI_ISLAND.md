# Kojiri splitter island

The grass island at the lake-road split carries measured signs K4 and K5. A
straight median had occupied part of its near edge. The optional island
generator replaces only the left median at guide 4,978–4,987 m. Its surfaces
are decorative. They leave the collision mesh, apron materials and driving
line untouched. A car may pass through them if it leaves the road.

## Survey and uncertainty

[Virtual Shizuoka FY2019](https://registry.opendata.aws/virtual_shizuoka/),
Shizuoka Prefecture via AIGID, [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
Derived profiles use airborne LP Ground and Ortho plus mobile Ground sheet
08MF8048. The route guide credits [OpenStreetMap contributors](https://www.openstreetmap.org/copyright).
See [mobile coverage](MMS.md) and [data sources](../DATA_SOURCES.md).

The [editable observations](../routes/skyline.island.toml) use metres
forward and left of the rigid guide tangent at 4,973 m. Convert to
JGD2011 / Japan Plane Rectangular CS VIII (EPSG:6676) east, north. Heights
retain the airborne LAS datum. No mobile offset is applied. Millimetre
storage precision does not establish positional accuracy.

| Edge | Matched sections | Airborne median rise | Mobile median rise | Median plan difference |
|---|---:|---:|---:|---:|
| Incoming branch | 20 | 18.0 cm | 17.2 cm | 5 cm |
| Through lane | 19 | 20.0 cm | 19.3 cm | 10 cm |
| Receding branch | 15 | 20.0 cm | 19.8 cm | 31 cm |

Sections use half-metre spacing along the local axes, with local medians
on either side of a sustained vertical step. Plan differences compare
the corresponding local coordinate, without aligning the two scans.
Mobile support thins along the receding branch and ends before the far tip.
The last edge relies mainly on the airborne survey. The scans locate the
bright dash pattern on surrounding asphalt. Those dashes are omitted from
the concrete. Grass and concrete finishes are procedural estimates.

The editable perimeter encloses 77.98 m². At the far tip the original lip
comes within about 3 cm of the prepared lane. Seven explicit lateral edits
of up to 28.7 cm reduce the proposed area to 77.08 m² while preserving every
rim elevation. Keep at least 30 cm between the full island outline and lane.
Retain the original observations when updating these edits.

Two fitted profiles sum to give turf height. The fit uses 2,416 airborne
returns more than 23 cm inside the outline. The central 90% of fit residuals
ranges from approximately −39 to +34 mm. Registration and vegetation
uncertainty remain. The grass surface uses adjoining strips sharing the same height
function. A narrow inward concrete cap covers
the outer cut. The existing sign supports pass through to the original
ground, so adding the island does not move the panels.

## Integration and checks

1. On an isolated prepared stage, call `plaza.add_plazas(target, folder, island=True)` after roadside placement. Omit the keyword to retain the
   ordinary median. The selector must match exactly once.
2. Prepare the landmarks and optional fixtures, followed by the display
   surface and apron. Only registered K4/K5 supports can occupy this island.
   A changed support, plate below the clearance threshold, buried lip or
   overlapping object fails the corresponding placement check.
3. After packaging, run the checks below with the prepared IR folder and
   matching private builder report.

```powershell
uv run --frozen python integrations/island.py $Prepared $Report
uv run --frozen pytest -q tests/test_island.py tests/test_fixtures.py tests/test_plaza.py
```

The island check compares each of the three kerb medians with both surveys,
requires more than 5 cm to the selected apron triangles, checks the strip
digest and material totals, and tests one designated sightline per replay
camera. Inspect the far exit lip, both poles and the approach at driver
height. Passing these checks does not establish off-road collision behavior,
visibility throughout a replay shot or in-game performance.
