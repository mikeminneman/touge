# Hakone toll departure clearance

**Retain the through path and road deck. Review the visible divider separately.**
In B37 the concrete beside the exit appears up to 3.62 m left of the
surveyed rise. The projected path, timing gates and deck avoid the measured
crest. A separate cluster of elevated returns just beyond the booth needs
inspection before any obstacle or widening proposal.

## Repeat the check offline

This is a read-only study of an archived forward Skyline preparation. It
uses the private `paths.json`, the matching stage, report and archived viewer
meshes, the [linked survey](JUNCTIONS.md) and the original local FY2019
LP Ground and Ortho sheets 08MF7057 and 08MF7058. It does not launch a
builder, install anything or download missing data.

```powershell
uv run --frozen python scripts/hakone_clearance.py "<B37 paths.json>" --archive 37 --chart
uv run --frozen pytest tests/test_hakone_clearance.py -q
```

The default local report is
`site/generated/projects/skyline/hakone-clearance/b37.json`. The optional
`--chart` writes a sibling PNG with an orthophoto overlay and the original
returns, visible section and collision profiles at 772.5 and 823 m. Keep
these derived outputs local. Use
`--output` for a new local JSON file when rerunning. Existing results are
preserved. For a later visual-only trial, substitute its number for 38 in
this example and use the same local data.

```powershell
uv run --frozen python scripts/hakone_clearance.py "<trial paths.json>" --archive 38 --baseline site/generated/projects/skyline/hakone-clearance/b37.json
```

The comparison requires the same raw surveys, lane register, deck, collision,
gates, original review flags and measured profiles. It reports error on
common sections and lists lost and new coverage separately. Removing
difficult sections cannot establish a better fit. Keep the kerb mesh name
`touge_plaza_kerb` or identify its archived replacement with `--kerb`.
This check assumes one continuous right-side feature per occupied section
and the existing road, paint, ground and apron mesh roles. A changed
through path or collision needs a new study.

## Why retain the guide and deck?

1. [Lane anchors](../routes/skylines.lanes.toml) choose the southbound
   opening. [The join](../src/touge/junctions.py) applies their left offset
   and two extents to the [guide](../routes/skylines.geojson) using
   shape-preserving interpolation. [Skyline settings](../routes/skyline.toml)
   mark 560–883 m as single lane. The covered section is estimated.
   Replaying the interior calculation exactly reproduces path and extents
   at 740–870 m. Smoothing changes the right extent by at most 5.63 cm.
2. [Plaza geometry](../integrations/plaza.py) places the centre of a
   52 cm strip 56 cm beyond the conservative right edge between
   [772 and 852 m](../routes/skyline.plazas.toml). This assumes a constant
   gap to the island. The field apron widens differently. The separate
   [apron exclusions](../routes/skyline.aprons.toml) are material decisions
   and do not define wheel contact.
3. At 768–855.5 m, all 9 gates, 97 straight-chord samples, 451 samples
   of the [driving spline](../integrations/drive_clearance.py) and 18 side
   probes at ±2 m meet TSD+ road triangles. Minimum spline clearance to
   the actual deck perimeter is 2.19 m. A 4.5 × 2.0 m rectangular test
   body aligned to the spline has at least 0.99 m to the deck boundary
   at the sampled poses. These dimensions are a diagnostic assumption.
   The camera, vehicle dynamics and game runtime are outside the test.
4. The measured inner lip remains outside the deck at all 174 supported
   half-metre sections. Its smallest apparent separation is 13 cm at
   823 m. That estimate depends on the section method and sampling.
   The closest sampled lip to the fitted driving spline is 2.58 m.
   Moving the entire road to align a decorative strip would sacrifice
   these independently checked clearances.

## What the driver could encounter

| Location in forward guide metres | Survey and archived B37 geometry | Review priority |
|---|---|---|
| 764.76–766.88 | Fourteen class-1 returns from three strips lie 1.21–1.39 m right of the fitted axis and 0.32–0.75 m above it. All project to flat TSD+ in the prepared collider. The centred test body overlaps none of those positions. A hypothetical 40 cm move right overlaps four. | Keep a warning. No object type, permanence or solid response is established. |
| 772–800 | On 56 paired sections, the concrete centre lies 0.94–3.62 m left of the rise, median 1.79 m. The strip visually crosses flat ground and has no rigid collision. The surveyed crest has a median rise of 15.5 cm. The corresponding GRS+ collision terrain retains a rounded 9.6 cm median rise. | An off-line player could pass through the graphic and then encounter a different ground profile farther right. Correct the visual alignment first. |
| Around 790 and 845 | The local rise weakens. The detector finds no continuous crest at 790 m. Sections 789 and 845.5 have only one supported strip profile. | Preserve the holds. Do not span uncertain openings with a continuous rigid kerb. |
| 823 m and the taper | Full surveyed width brings the inner lip close to the deck. A 52 cm visual strip centred on the measured crest has at least 37 cm apparent clearance at the supported sections. | If used, report the narrower visual width as a design choice. Check the full replacement geometry and both tips. |

A future visual attempt should fit the supported crest in the survey frame,
retain the existing elevation profile and account for the rise already
present in terrain. Avoid adding a second full kerb height. Recheck the
apron, hazard tips and surroundings independently. The existing 800 kerb
display triangles clear the deck by at least 29.4 cm in plan. Any change
to physical surfaces or obstacles needs separate seam and contact tests.

## Evidence and limitations

The [section detector](../scripts/hakone_cross_sections.py) uses original
laser returns within ±0.85 m along the fitted path, rejecting elevations
more than 39 cm from the extended fit. It searches to the right for a
broad rise above both flanks. Width is estimated at half local rise.
The 5 cm sampling pitch does not imply 5 cm accuracy. Of 174 detected
profiles, 172 have at least two supporting flight strips. These are
repeatability checks within one survey. Every one of the 196 original
road review flags in the study interval remains in the report.

The aerial and laser check of the rendered right stripe is contextual.
At 767–771.5 m the bright hatch produces 36.8–69.7 levels of local photo
contrast. At 772–800 m, median contrast is 0.0 and the median class-2
intensity ratio to sidebands is 0.95. The stripe is an inferred guide.
Weak contrast cannot prove that paint was absent. Do not use it to move
the deck or erase the line automatically. The [mobile coverage audit](MMS.md)
provides no independent overlap at this toll.

Coordinates are EPSG:6676 east and north in metres. Prepared axes are east,
up and south with original survey elevations. The report uses forward guide
metres from Nagao, with positive offsets to the driver's left. All surface
checks are against prepared inputs and archived display geometry. No test
here demonstrates a native runtime collision.

Shizuoka Prefecture, Virtual Shizuoka FY2019 LP Ground and Ortho via AIGID,
processed by Touge under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
Guide © [OpenStreetMap contributors](https://www.openstreetmap.org/copyright)
under ODbL. See [data sources](../DATA_SOURCES.md).
